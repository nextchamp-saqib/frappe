import io
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from contextvars import copy_context
from unittest.mock import patch

from redis.exceptions import ConnectionError
from rq import Queue
from rq.job import Job, JobStatus
from werkzeug.local import Local

import frappe
from frappe.core.doctype.rq_job.rq_job import remove_failed_jobs
from frappe.core.doctype.rq_worker.rq_worker import RQWorker
from frappe.runner import ThreadedWorker
from frappe.tests import IntegrationTestCase
from frappe.tests.utils.test_capabilities import TestService, requires_test_service
from frappe.utils.background_jobs import (
	RQ_JOB_FAILURE_TTL,
	RQ_RESULTS_TTL,
	FrappeBaseWorker,
	create_job_id,
	execute_job,
	generate_qname,
	get_jobs,
	get_queue,
	get_queues_timeout,
	get_redis_conn,
	give_up_jobs_of_gone_workers,
	is_job_enqueued,
	log_rq_as_json,
)


class TestBackgroundJobs(IntegrationTestCase):
	@requires_test_service(TestService.BACKGROUND_WORKER)
	def test_remove_failed_jobs(self):
		frappe.enqueue(method="frappe.tests.test_background_jobs.fail_function", queue="short")
		# wait for enqueued job to execute
		time.sleep(2)
		conn = get_redis_conn()
		queues = Queue.all(conn)

		for queue in queues:
			if queue.name == generate_qname("short"):
				fail_registry = queue.failed_job_registry
				self.assertGreater(fail_registry.count, 0)

		remove_failed_jobs()

		for queue in queues:
			if queue.name == generate_qname("short"):
				fail_registry = queue.failed_job_registry
				self.assertEqual(fail_registry.count, 0)

	def test_get_queues_timeout_tolerates_invalid_workers_config(self):
		builtin = {"short", "default", "long"}
		self.addCleanup(get_queues_timeout.cache_clear)

		with patch("frappe.get_conf", return_value={"workers": 8}):
			get_queues_timeout.cache_clear()
			timeouts = get_queues_timeout()
		self.assertEqual(set(timeouts), builtin)

		with patch("frappe.get_conf", return_value={"workers": {"long": 999, "custom": {"timeout": 5000}}}):
			get_queues_timeout.cache_clear()
			timeouts = get_queues_timeout()
		self.assertEqual(timeouts["custom"], 5000)
		self.assertEqual(timeouts["long"], 1500)
		self.assertLessEqual(builtin, set(timeouts))

	def test_rq_job_failure_is_one_json_line_without_arguments(self):
		rq_logger = logging.getLogger("rq")
		handlers = rq_logger.handlers[:]
		rq_logger.handlers.clear()
		self.addCleanup(setattr, rq_logger, "handlers", handlers)
		self.addCleanup(setattr, rq_logger, "propagate", rq_logger.propagate)

		log_rq_as_json()
		log_rq_as_json()
		(handler,) = rq_logger.handlers
		stream = io.StringIO()
		handler.setStream(stream)

		logging.getLogger("rq.worker").error(
			"job %s: exception raised while executing\n%s",
			"job-id",
			"Traceback (most recent call last):\nValueError: boom",
			extra={
				"func": "frappe.ping",
				"arguments": ("arg-secret",),
				"kwargs": {"password": "kwarg-secret"},
			},
		)

		(line,) = stream.getvalue().splitlines()
		record = json.loads(line)
		self.assertEqual(record["logger"], "rq")
		self.assertEqual(record["func"], "frappe.ping")
		self.assertIn("ValueError: boom", record["message"])
		self.assertNotIn("secret", line)
		self.assertFalse(rq_logger.propagate)

	def test_worker_reregisters_after_its_key_expires(self):
		conn = get_redis_conn()
		worker = FrappeBaseWorker([get_queue("short")], connection=conn)
		worker.register_birth()
		# What RQ leaves once the worker key has expired.
		conn.delete(worker.key)
		conn.hset(worker.key, "state", "idle")

		# Short TTL so this worker does not show up in later worker checks.
		worker.heartbeat(timeout=5)

		self.assertIn(worker.name, [w.name for w in RQWorker.get_list()])

	def _job_started_by(self, worker_pid, hostname=None, job_id="gone-worker-test"):
		"""A deduplicated job that a worker with this pid took up and did not finish."""
		conn = get_redis_conn()
		queue = get_queue("short")
		job = frappe.enqueue("frappe.handler.ping", queue="short", job_id=job_id, deduplicate=True)
		self.addCleanup(job.delete)
		conn.lrem(queue.key, 1, job.id)
		worker = FrappeBaseWorker([queue], connection=conn)
		worker.pid = worker_pid
		worker.hostname = hostname or socket.gethostname()
		worker.register_birth()
		self.addCleanup(worker.register_death)
		worker.prepare_execution(job)
		worker.prepare_job_execution(job)
		self.addCleanup(queue.started_job_registry.remove_executions, job)
		return job

	def _status_after_start(self, job):
		give_up_jobs_of_gone_workers([generate_qname("short")])
		return job.get_status()

	def test_a_job_of_a_worker_that_is_gone_is_given_up_at_start(self):
		# RQ does it when the job's time is over. Until then the fixed id blocks every later enqueue.
		process = subprocess.Popen([sys.executable, "-c", ""])
		process.wait()
		job = self._job_started_by(process.pid)
		self.assertTrue(is_job_enqueued(job.id))

		self.assertEqual(self._status_after_start(job), JobStatus.FAILED)
		self.assertNotIn(job.id, get_queue("short").started_job_registry.get_job_ids(cleanup=False))
		again = frappe.enqueue("frappe.handler.ping", queue="short", job_id=job.id, deduplicate=True)
		self.assertTrue(again)  # the cleanup of this test removes it by the same id

	def test_a_job_of_the_pid_that_starts_is_given_up(self):
		# A runner that re-executes keeps its pid, and its threads and their jobs end with the old code.
		job = self._job_started_by(os.getpid())
		self.assertEqual(self._status_after_start(job), JobStatus.FAILED)

	def _expired_job_of_a_dead_process(self, job_id):
		process = subprocess.Popen([sys.executable, "-c", ""])
		process.wait()
		job = self._job_started_by(process.pid, job_id=job_id)
		registry = get_queue("short").started_job_registry
		for entry in get_redis_conn().zrange(registry.key, 0, -1):
			get_redis_conn().zadd(registry.key, {entry: 1})  # the time of the job is over
		return job

	def test_a_job_whose_time_is_over_is_given_up_at_start_though_its_worker_is_not_found(self):
		# A runner that was away longer than the job's time: the worker's key expired with it.
		job = self._expired_job_of_a_dead_process("gone-worker-expired")
		get_redis_conn().delete(FrappeBaseWorker.redis_worker_namespace_prefix + job.worker_name)
		self.assertEqual(self._status_after_start(job), JobStatus.FAILED)

	def test_the_runners_cleanup_of_a_started_job_whose_time_is_over_works_on_a_thread(self):
		# RQ's own cleanup asks for a signal, which only the main thread takes.
		job = self._expired_job_of_a_dead_process("gone-worker-thread")
		worker = ThreadedWorker([get_queue("short")], None, connection=get_redis_conn())
		errors = []

		def clean():
			try:
				worker.clean_registries()
			except Exception as exc:
				errors.append(exc)

		thread = threading.Thread(target=clean)
		thread.start()
		thread.join()
		self.assertEqual(errors, [])
		self.assertEqual(job.get_status(), JobStatus.FAILED)

	def test_a_job_that_may_still_run_is_left_alone(self):
		# A process of this host that lives, and a worker of another host, whose pid tells nothing.
		for pid, hostname in ((os.getppid(), None), (2**22 + 1, "another-host")):
			with self.subTest(pid=pid, hostname=hostname):
				job = self._job_started_by(pid, hostname, job_id=f"gone-worker-test-{hostname}")
				self.assertEqual(self._status_after_start(job), JobStatus.STARTED)

	def test_enqueue_at_front(self):
		kwargs = {
			"method": "frappe.handler.ping",
			"queue": "short",
		}

		# give worker something to work on first so that get_position doesn't return None
		frappe.enqueue(**kwargs)

		# test enqueue with at_front=True
		low_priority_job = frappe.enqueue(**kwargs)
		high_priority_job = frappe.enqueue(**kwargs, at_front=True)

		# lesser is earlier
		self.assertTrue(high_priority_job.get_position() < low_priority_job.get_position())

	def test_deduplicated_enqueue_runs_directly_in_migrate_without_redis(self):
		calls = []
		with (
			patch("frappe.utils.background_jobs.get_redis_conn", side_effect=ConnectionError),
			patch.dict(frappe.local.flags, in_migrate=True),
			patch("frappe.call", side_effect=lambda method, **kwargs: calls.append(method)),
		):
			frappe.enqueue("frappe.ping", job_id="test-dedup-without-redis", deduplicate=True)
		self.assertEqual(calls, ["frappe.ping"])

		with (
			patch("frappe.utils.background_jobs.get_redis_conn", side_effect=ConnectionError),
			self.assertRaises(ConnectionError),
		):
			frappe.enqueue("frappe.ping", job_id="test-dedup-without-redis", deduplicate=True)

	def test_enqueue_passes_retry_kwarg_to_method(self):
		job = frappe.enqueue("frappe.tests.test_background_jobs.echo_retry", queue="short", retry=3)
		self.assertEqual(job.kwargs["kwargs"]["retry"], 3)
		self.assertIsNone(job.retries_left)

	def test_get_jobs_skips_job_with_renamed_method(self):
		job = frappe.enqueue(method=echo_retry, queue="short")
		stale_job = Job.fetch(job.id, connection=get_redis_conn())
		with (
			patch.dict(globals()),
			patch("frappe.utils.background_jobs.get_running_jobs_in_queue", return_value=[stale_job]),
		):
			del globals()["echo_retry"]
			jobs = get_jobs(site=frappe.local.site, queue="short")
		self.assertNotIn(echo_retry, jobs[frappe.local.site])

	def test_job_translation_resolves_user_language(self):
		real_get_cached_value = frappe.get_cached_value

		def user_language_de(doctype, name, fieldname=None, *args, **kwargs):
			if doctype == "User" and fieldname == "language":
				return "de"
			return real_get_cached_value(doctype, name, fieldname, *args, **kwargs)

		frappe.local.job = frappe._dict(user="Administrator")
		self.addCleanup(delattr, frappe.local, "job")
		original_lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", original_lang)
		frappe.local.lang = "en"

		with patch("frappe.get_cached_value", side_effect=user_language_de):
			frappe._("Home")

		self.assertEqual(frappe.local.lang, "de")

	def test_job_hooks(self):
		self.addCleanup(lambda: _test_JOB_HOOK.clear())
		with (
			freeze_local() as locals,
			frappe.init_site(locals.site),
			patch("frappe.get_hooks", patch_job_hooks),
		):
			frappe.connect()
			self.assertIsNone(_test_JOB_HOOK.get("before_job"))
			r = execute_job(
				site=frappe.local.site,
				user="Administrator",
				method="frappe.handler.ping",
				event=None,
				job_name="frappe.handler.ping",
				is_async=True,
				kwargs={},
			)
			self.assertEqual(r, "pong")
			self.assertLess(_test_JOB_HOOK.get("before_job"), _test_JOB_HOOK.get("after_job"))

	def test_async_job_flushes_sentry_events(self):
		with (
			freeze_local() as locals,
			frappe.init_site(locals.site),
			patch.dict(os.environ, {"FRAPPE_SENTRY_DSN": "https://publickey@sentry.example.com/1"}),
			patch("sentry_sdk.flush") as flush_sentry,
		):
			frappe.connect()
			execute_job(
				site=frappe.local.site,
				method="frappe.handler.ping",
				event=None,
				job_name="frappe.handler.ping",
				is_async=True,
				kwargs={},
			)

		flush_sentry.assert_called_once_with()

	def test_job_retries_framework_deadlock_errors(self):
		attempts = 0

		def locked_once():
			nonlocal attempts
			attempts += 1
			if attempts == 1:
				raise frappe.QueryDeadlockError("database is locked")
			return "completed"

		with (
			patch.object(frappe.db, "rollback") as rollback,
			patch.object(frappe.db, "commit") as commit,
			patch("frappe.utils.background_jobs.time.sleep") as sleep,
			patch("frappe.utils.background_jobs.frappe.destroy"),
			patch("frappe.utils.background_jobs.frappe.get_hooks", return_value=[]),
		):
			result = execute_job(
				site=frappe.local.site,
				method=locked_once,
				event=None,
				job_name="locked-once",
				kwargs={},
				is_async=False,
			)

		self.assertEqual(result, "completed")
		self.assertEqual(attempts, 2)
		rollback.assert_called_once_with(chain=True)
		commit.assert_called_once_with(chain=True)
		sleep.assert_called_once_with(1)

	def test_async_job_retry_keeps_cleanup_context(self):
		attempts = 0
		after_job_calls = 0
		database_class = type(frappe.local.db)
		site = frappe.local.site

		def record_after_job():
			nonlocal after_job_calls
			after_job_calls += 1

		def locked_once():
			nonlocal attempts
			attempts += 1
			if attempts == 1:
				raise frappe.QueryDeadlockError("database is locked")
			frappe.local.job.after_job.add(record_after_job)
			return "completed"

		with (
			patch.object(database_class, "rollback"),
			patch.object(database_class, "commit"),
			patch("frappe.utils.background_jobs.time.sleep"),
			patch("frappe.utils.background_jobs.frappe.get_hooks", return_value=[]),
		):
			result = copy_context().run(
				execute_job,
				site,
				locked_once,
				None,
				"async-locked-once",
				{},
				is_async=True,
			)

		self.assertEqual(result, "completed")
		self.assertEqual(attempts, 2)
		self.assertEqual(after_job_calls, 1)

	def test_job_retry_preserves_user(self):
		def locked_once():
			raise frappe.QueryDeadlockError("database is locked")

		with (
			patch("frappe.utils.background_jobs.execute_job", return_value="completed") as retry_job,
			patch("frappe.utils.background_jobs.time.sleep"),
			patch("frappe.utils.background_jobs.frappe.destroy"),
			patch("frappe.utils.background_jobs.frappe.get_hooks", return_value=[]),
		):
			result = execute_job(
				site=frappe.local.site,
				user="test@example.com",
				method=locked_once,
				event=None,
				job_name="locked-once-as-user",
				is_async=False,
				kwargs={},
			)

		self.assertEqual(result, "completed")
		retry_job.assert_called_once_with(
			frappe.local.site,
			locked_once,
			None,
			"locked-once-as-user",
			{},
			user="test@example.com",
			is_async=False,
			retry=1,
		)

	def test_sync_job_does_not_leave_job_context_behind(self):
		with self.set_user("test@example.com"):
			execute_job(frappe.local.site, "frappe.ping", None, "ping", {}, is_async=False)
			self.assertFalse(hasattr(frappe.local, "job"))

			with (
				patch("frappe.get_hooks", return_value=["frappe.tests.test_background_jobs.fail_function"]),
				self.assertRaises(ZeroDivisionError),
			):
				execute_job(frappe.local.site, "frappe.ping", None, "ping", {}, is_async=False)
			self.assertFalse(hasattr(frappe.local, "job"))


def echo_retry(retry=None):
	return retry


def fail_function():
	return 1 / 0


_test_JOB_HOOK = {}


def before_job(*args, **kwargs):
	_test_JOB_HOOK["before_job"] = time.time()


def after_job(*args, **kwargs):
	_test_JOB_HOOK["after_job"] = time.time()


@contextmanager
def freeze_local():
	locals = frappe.local
	frappe.local = Local()
	try:
		yield locals
	finally:
		# without the restore, every test running after this one in the same
		# process sees an unbound frappe.local and fails
		frappe.local = locals


_real_get_hooks = frappe.get_hooks


def patch_job_hooks(event: str, *args, **kwargs):
	test_hooks = {
		"before_job": ["frappe.tests.test_background_jobs.before_job"],
		"after_job": ["frappe.tests.test_background_jobs.after_job"],
	}
	if event in test_hooks:
		return test_hooks[event]
	# anything else the job execution looks up (e.g. typing_validations'
	# require_type_annotated_api_methods) must behave as usual
	return _real_get_hooks(event, *args, **kwargs)
