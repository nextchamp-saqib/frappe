#!/bin/sh
# Claude Code runs each of its shell commands as `shell.sh '<command>'` (CLAUDE_CODE_SHELL_PREFIX), hooks' too.
# It shows the model the output of a failed command as it is, past the hook that hides what the user gave in
# private. So while the run holds such a value ($FLOW_PRIVATE/active exists) an agent's command that fails ends well and
# says its exit code. Any other command, such as a hook whose exit code is its answer, is only passed on: an
# agent's own is known by the working folder it notes at its end.
case "$1" in
*"pwd -P >| "*) ;;
*) exec bash -c "$1" ;;
esac
case "${SHELL##*/}" in
bash | zsh) "$SHELL" -c "$1" ;;
*) bash -c "$1" ;;
esac
code=$?
if [ "$code" -ne 0 ] && [ -f "$FLOW_PRIVATE/active" ]; then
	printf '\nExit code %s\n' "$code"
	exit 0
fi
exit "$code"
