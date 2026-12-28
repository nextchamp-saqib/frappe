"""Session configuration — its own module so the agent loop can read it without
importing the session lifecycle (which imports the loop)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Annotated, Any, Literal

from pydantic import (
	BaseModel,
	ConfigDict,
	Field,
	PrivateAttr,
	field_validator,
	model_serializer,
	model_validator,
)

from flow_harness.events import ReasoningEffort

# a custom provider's API (`model.providers.builtin.APIS`)
ProviderApi = Literal["chat_completions", "anthropic_messages", "responses", "gemini"]

# the sub-agent every session has: a copy of the caller with a fresh context
GENERAL_AGENT = "general"


HeaderName = Annotated[str, Field(pattern=r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")]
HeaderValue = Annotated[str, Field(pattern=r"^([!-~]([ -~]*[!-~])?)?$")]


class HttpServer(BaseModel):
	model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
	url: str
	headers: dict[HeaderName, HeaderValue] = Field(
		default_factory=dict, repr=False, exclude_if=lambda h: not h
	)
	enabled_tools: list[str] = Field(min_length=1)
	tool_timeout_sec: int | None = None

	@model_validator(mode="after")
	def _check_headers(self) -> HttpServer:
		if self.headers and re.search(r'[\x00-\x20\x7f"\\]', self.url):
			raise ValueError("Encode spaces, controls, quotes and backslashes in the MCP URL")
		if len({key.lower() for key in self.headers}) != len(self.headers):
			raise ValueError("Duplicate HTTP header name")
		return self


class CodexConfig(BaseModel):
	"""The launcher precedes the installed codex command, including on resume."""

	model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
	launcher: list[str] = Field(default_factory=list)
	pre_tool_use: list[str] = Field(default_factory=list)

	mcp_servers: dict[str, HttpServer] = Field(default_factory=dict)
	web_search: bool = False


class SessionConfig(BaseModel):
	"""Configuration for an agent session.

	Attributes:
		session_id: Client-provided id (else generated); lets a client keep one identity
			across its own store and the daemon (e.g. Flow Session name).
		title: Display title. Generated in the background from the first user message;
			a client-set value suppresses generation.
		preset: The client's agent preset the session was made from, kept for the
			client to show; the daemon never reads it.
		engine: What runs the turns: Flow's own loop, or the machine's installed Claude Code or Codex
			(docs/architecture.md, "Engines").
		claude_code: What only the `claude-code` engine reads.
		model: The model to use.
		reasoning_effort: How hard the model should think, on pi's ladder
			(off/minimal/low/medium/high/xhigh/max). None = provider default (no
			reasoning parameter is sent); "off" disables thinking where the provider
			has a switch.
		system_preamble: Replaces the default body (intro, tools list, guidelines) of
			the composed prompt.
		system_suffix: Appended after the body, before the project context (the
			client-injection point).
		system_prompt: Verbatim system prompt; when set, composition is skipped. When
			None (default), `SessionStore.create` composes the prompt from the preamble,
			AGENTS.md files, and suffix, and stores the result here.
		system_append: Appended to the end of the resolved prompt, composed or verbatim
			(the `--append-system-prompt` flag of the TUI and the web command).
		tools: Built-in and bundled tools available to the agent, by name.
		subagents: Sub-agents the `subagent` tool can run, beside `general`.
		max_concurrent_subagents: How many sub-agents may run at once; later ones wait.
		extension_tools: Extension tools available to the agent; None means every loaded one.
		client_tools: Schemas registered by a client.
		callback_url: Where client tools and opted-in run terminals are dispatched.
		callback_token: Shared secret sent as X-Harness-Token on callbacks; a site's
			session sends the site's current token instead.
		callback_headers: Extra headers sent on every callback, for a host that routes by one.
		callback_timeout: Seconds to wait for a callback to answer.
		notify_run_ended: Report durable run terminals through callback_url.
		user_context: Opaque context passed back on callbacks.
		credential_id: Named user-global credential; inferred from model prefix when absent.
		api_key: Client-supplied model API key, used instead of the daemon's credential
			store. Redacted in API responses.
		api_base: Endpoint override that travels with `api_key`.
		api: The API of a provider Flow does not know, served at `api_base`: `chat_completions`,
			`anthropic_messages`, `responses` or `gemini`.
		model_params: Extra provider params sent with every model call.
		small_model: The model for side jobs such as the title; None uses `model`.
		suggest_replies: After a run ends, offer the user a few next messages.
		web_search: The search provider `web_search` queries, with its key.
		confirm_tools: Extra tools that pause for approval, on top of each tool's own
			default.
		approval_mode: What happens at a gate. `ask` pauses for the user; `auto` has
			`small_model` (else `model`) judge the call against what the user asked for,
			running it if allowed and pausing with the reason if not; `auto_approve` runs everything,
			as unattended runs (triggers) do.
		review_instructions: What the `auto` reviewer should be strict about, in the host's
			terms; None uses the coding default.
		time_zone: Accepted for sessions saved with the user’s time zone.
		skills_enabled: Discover harness-neutral skills for this session.
		skill_paths: Additional skill files or directories, resolved from `cwd`.
		auto_compact: Compact near the model's window; recover from overflow once per run.
		compact_threshold_tokens: Compact past this estimate; default derives from the window.
		cwd: Current working directory.
		max_turns: Maximum allowed turns.
		token_budget: Spend cap on a run's fresh tokens, shared with the sub-agents
			inside it; None means no cap. Cache reads are discounted by the providers,
			so they are left out.
		stream: Consume the model as a token stream (vs a single response).
	"""

	model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

	session_id: str | None = None
	title: str | None = None
	preset: str | None = None
	engine: Literal["flow", "claude-code", "codex"] = "flow"
	codex: CodexConfig = Field(default_factory=CodexConfig, exclude_if=lambda own: own == CodexConfig())
	claude_code: ClaudeCodeConfig = Field(default_factory=lambda: ClaudeCodeConfig())
	model: str = "mock"
	reasoning_effort: ReasoningEffort | None = None
	system_preamble: str | None = None
	system_suffix: str | None = None
	system_prompt: str | None = None
	system_append: str | None = None
	tools: list[str] = Field(default_factory=lambda: ["bash", "read", "write", "edit", "subagent"])
	subagents: list[SubagentConfig] = Field(default_factory=list)
	max_concurrent_subagents: int = Field(default=5, ge=1)
	extension_tools: list[str] | None = None
	client_tools: list[dict] = Field(default_factory=list)
	callback_url: str | None = None
	callback_token: str | None = None
	callback_headers: dict[str, str] = Field(default_factory=dict)
	callback_timeout: float = Field(default=120, gt=0)
	notify_run_ended: bool = False
	user_context: dict = Field(default_factory=dict)
	credential_id: str | None = None
	api_key: str | None = None
	api_base: str | None = None
	api: ProviderApi | None = None
	model_params: dict[str, Any] = Field(default_factory=dict)
	small_model: SmallModelConfig | None = None
	suggest_replies: bool = False
	web_search: WebSearchConfig = Field(default_factory=lambda: WebSearchConfig())
	confirm_tools: list[str] = Field(default_factory=list)
	approval_mode: Literal["ask", "auto", "auto_approve"] = "auto"
	review_instructions: str | None = None
	time_zone: str | None = None
	skills_enabled: bool = True
	skill_paths: list[str] = Field(default_factory=list, max_length=32)
	auto_compact: bool = True
	compact_threshold_tokens: int | None = Field(default=None, gt=0)
	cwd: str = "."
	max_turns: int = 500
	token_budget: int | None = Field(default=None, gt=0)
	stream: bool = True
	_read_site_token: Callable[[], str | None] | None = PrivateAttr(default=None)  # set by the store

	@model_validator(mode="after")
	def _check_agents(self) -> SessionConfig:
		names = [agent.name for agent in self.subagents]
		if GENERAL_AGENT in names:
			raise ValueError(f"agent name {GENERAL_AGENT!r} is reserved")
		if len(set(names)) != len(names):
			raise ValueError("agent names must be unique")
		return self

	def redacted(self) -> dict:
		data = self.model_dump()
		for secret in ("callback_token", "api_key"):
			if data.get(secret):
				data[secret] = "***"
		for agent in [*data["subagents"], data["small_model"] or {}, data["web_search"]]:
			if agent.get("api_key"):
				agent["api_key"] = "***"
		for server in data.get("codex", {}).get("mcp_servers", {}).values():
			if "headers" in server:
				server["headers"] = dict.fromkeys(server["headers"], "***")
		for server in data["claude_code"]["mcp_servers"].values():
			for field in ("env", "headers"):
				if isinstance(server.get(field), dict):
					server[field] = dict.fromkeys(server[field], "***")
		return data


class ClaudeCodeConfig(BaseModel):
	"""What a session of the `claude-code` engine sets beyond the shared fields: `cwd`,
	`model`, `reasoning_effort`, the prompt fields, `tools` and `client_tools`.

	Attributes:
		tools: Claude Code's built-in tools by its own names; None maps the session's
			`tools` (`read` to Read, `grep` to Grep and Glob, ...). These run without asking.
		mcp_servers: Extra MCP servers, as in `.mcp.json`. Env and header values are redacted in
			API responses.
		own_mcp: Also load the MCP servers of Claude Code's own setup (the user's, the project's
			and the local ones, as `setting_sources` names them). Off, nothing else is loaded; a
			tool of a server not named here (one an agent's own definition carries) is refused,
			and the tools that read servers' resources are hidden.
		setting_sources: Which of Claude Code's own settings to load, CLAUDE.md and skills included.
		memory_excludes: CLAUDE.md files of those settings not loaded (Claude Code's `claudeMdExcludes`:
			absolute paths or globs), such as a user's own file written for another tool. Their hooks and
			skills still load.
		settings: More of Claude Code's own settings for this session, by the names of its settings files
			(`includeGitInstructions`, `skillOverrides`, ...); they outrank those of `setting_sources`. Not `env`,
			whose keys API responses would show, nor the hooks and `claudeMdExcludes`, which are Flow's to set.
		add_dirs: Folders it may use beside `cwd`.
		launcher: A command put before `claude`, such as a sandbox. It must replace itself
			with the command it is given, so that a stop reaches it.
		mcp_tools: Per server, the only tools of it that may be called. A call of any other tool
			of a server named here is refused before it runs, by a hook, so a tool the server adds
			later is shut too. The other servers of `mcp_servers` are not limited, but without
			`own_mcp` a tool of theirs whose name holds `__` is refused: it may be another server's.
		disallowed_tools: Tools Claude Code does not show the model at all (`--disallowedTools`),
			such as the writing tools of a server `mcp_tools` limits.
		permission_mode: Claude Code's `--permission-mode`. Flow wires no prompt for its
			approvals, so any mode but `bypassPermissions` refuses, in an unattended run, a tool
			call that mode would ask about.
		continue_from: `<claude session>/<message>` of a Claude Code chat made elsewhere: the first
			run is a branch of it, as after a rewind, and the original stays as it is. Once the
			session has a chat of its own, that one goes on.
		prompt_snapshot: Claude Code keeps the system prompt and the tool definitions a chat began with, so that a
			change does not store the whole chat in the prompt cache again: a new `system_prompt`, or a tool's new
			description or parameters, reaches an open chat only after its next compaction, and what must hold at
			once goes with the next message. An added tool is announced to the chat and found through tool search,
			and a removed one is refused. A chat of `continue_from` is sent what holds at each run until its first
			compaction. False: every chat is, such as one whose recorded prompt is an old one.
		deferred_tools: Of the session's own tools, by the name in their schema, those Claude Code may keep behind
			its tool search; its other own tools are always loaded, while those of `mcp_servers` and `own_mcp` may
			wait behind the search too. Name at least one that is rarely used: without a
			deferred tool from its first request, the first tool added to an open chat stores it in the cache again.
	"""

	model_config = ConfigDict(extra="forbid")

	tools: list[str] | None = None
	mcp_servers: dict[str, dict[str, Any]] = Field(default_factory=dict)
	own_mcp: bool = False
	mcp_tools: dict[str, list[str]] = Field(default_factory=dict)
	disallowed_tools: list[str] = Field(default_factory=list)
	setting_sources: list[Literal["user", "project", "local"]] = Field(default_factory=list)
	memory_excludes: list[str] = Field(default_factory=list)
	settings: dict[str, Any] = Field(default_factory=dict)
	add_dirs: list[str] = Field(default_factory=list)
	launcher: list[str] = Field(default_factory=list)
	permission_mode: Literal["bypassPermissions", "acceptEdits", "default", "dontAsk", "plan"] = (
		"bypassPermissions"
	)
	continue_from: str | None = Field(default=None, pattern=r"^[^/\s]+/[^/\s]+$")
	prompt_snapshot: bool = True
	deferred_tools: list[str] = Field(default_factory=list)

	@model_validator(mode="after")
	def _check_tool_servers(self) -> ClaudeCodeConfig:
		# Claude Code writes other characters of a server's name otherwise in its tools' names, and splits them on `__`:
		# the gate could not tell such a server's tools, and would let them through
		for server in self.mcp_tools:
			if not re.fullmatch(r"[A-Za-z0-9-]+(_[A-Za-z0-9-]+)*", server):
				raise ValueError(f"mcp_tools: {server!r} must be letters, digits, '-' and single '_'")
		return self

	@field_validator("settings")
	@classmethod
	def _check_settings(cls, settings: dict[str, Any]) -> dict[str, Any]:
		# the gate on MCP tools is a hook in the same settings; `env` may hold keys, which only `mcp_servers` hides
		if taken := {"hooks", "disableAllHooks", "claudeMdExcludes", "env"} & set(settings):
			raise ValueError(f"settings: {', '.join(sorted(taken))} cannot be set here")
		return settings

	@model_serializer(mode="wrap")
	def _only_when_set(self, handler):
		"""A session saved without a chat from elsewhere stays one the code before it can open."""
		data = handler(self)
		if data.get("continue_from") is None:
			data.pop("continue_from", None)
		for key in (
			"own_mcp",
			"mcp_tools",
			"disallowed_tools",
			"memory_excludes",
			"settings",
			"deferred_tools",
		):
			if not data.get(key):
				data.pop(key, None)
		if data.get("permission_mode") == "bypassPermissions":
			data.pop("permission_mode", None)
		if data.get("prompt_snapshot"):
			data.pop("prompt_snapshot", None)
		return data


class SmallModelConfig(BaseModel):
	"""A cheaper model for side jobs, with its own credentials.

	Attributes:
		model: The model to use.
		api_key: Client-supplied model API key that replaces the daemon's credential
			store. Redacted in API responses.
		api_base: Endpoint override that travels with `api_key`.
		api: The API of a provider Flow does not know.
		model_params: Extra provider params for its calls.
	"""

	model_config = ConfigDict(extra="forbid")

	model: str = Field(min_length=1)
	api_key: str | None = None
	api_base: str | None = None
	api: ProviderApi | None = None
	model_params: dict[str, Any] = Field(default_factory=dict)


class SubagentConfig(BaseModel):
	"""An agent the `subagent` tool can run; an unset field inherits the session's value.

	Attributes:
		name: What the model passes as `agent`; unique per session, and never `general`.
		description: What the agent is for, listed in the tool's description.
		model: The model to use.
		api_key: Client-supplied model API key that replaces the daemon's credential
			store. Redacted in API responses.
		api_base: Endpoint override that travels with `api_key`.
		api: The API of a provider Flow does not know.
		model_params: Extra provider params for the child's model calls; like `api_key`,
			never inherited once the child sets its own model.
		reasoning_effort: How hard the model should think.
		system_prompt: Verbatim system prompt.
		tools: Built-in and bundled tools, by name; `subagent` is never one of them.
		extension_tools: Extension tools available to the child; None means the session's.
		client_tools: Schemas registered by a client, for the child.
		confirm_tools: Extra tools that pause for approval inside the child.
		max_turns: Maximum allowed turns for the child.
		user_context: Opaque context passed back on the child's callbacks.
	"""

	model_config = ConfigDict(extra="forbid")

	name: str = Field(min_length=1, max_length=64)
	description: str = ""
	model: str | None = None
	api_key: str | None = None
	api_base: str | None = None
	api: ProviderApi | None = None
	model_params: dict[str, Any] | None = None
	reasoning_effort: ReasoningEffort | None = None
	system_prompt: str | None = None
	tools: list[str] | None = None
	extension_tools: list[str] | None = None
	client_tools: list[dict] | None = None
	confirm_tools: list[str] | None = None
	max_turns: int | None = Field(default=None, ge=1)
	user_context: dict | None = None


class WebSearchConfig(BaseModel):
	"""Where `web_search` sends a query.

	Attributes:
		provider: The search service; duckduckgo is the one that needs no key.
		api_key: The provider's key. Redacted in API responses.
	"""

	model_config = ConfigDict(extra="forbid")

	provider: Literal["duckduckgo", "brave", "tavily", "exa"] = "duckduckgo"
	api_key: str | None = None

	@model_validator(mode="after")
	def _check_key(self) -> WebSearchConfig:
		if self.provider != "duckduckgo" and not self.api_key:
			raise ValueError(f"web search with {self.provider} needs an api_key")
		return self


GENERAL_SUBAGENT = SubagentConfig(name=GENERAL_AGENT, description="a copy of you with a fresh context")


def known_agents(subagents: Iterable[SubagentConfig]) -> dict[str, SubagentConfig]:
	"""The agents a session offers, by name, the general one first."""
	return {item.name: item for item in (GENERAL_SUBAGENT, *subagents)}
