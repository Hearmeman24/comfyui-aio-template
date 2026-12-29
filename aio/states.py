"""Every status name the app stores or shows, declared once.

Stored lifecycles (DownloadJob, PackInstall, ComfyProcess) each have one
transition table; every write goes through `transition()`. Readiness, file
location and lock state are derived by pure functions elsewhere, so they are
plain enums here with no table.

`python -m aio.gen_states` writes these lists to web/src/generated/states.ts.
"""
from enum import StrEnum


class Readiness(StrEnum):
    NOT_INSTALLED = "not_installed"
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    SAVING_TO_VOLUME = "saving_to_volume"
    READY = "ready"
    MISSING_FILES = "missing_files"
    NEEDS_PACK = "needs_pack"
    NEEDS_RESTART = "needs_restart"
    NEEDS_TOKEN = "needs_token"
    UPDATE_AVAILABLE = "update_available"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class DownloadJobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PackInstallState(StrEnum):
    QUEUED = "queued"
    CLONING = "cloning"
    INSTALLING_DEPS = "installing_deps"
    INSTALLED = "installed"
    FAILED = "failed"


class ComfyProcessState(StrEnum):
    ABSENT = "absent"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    KILLING = "killing"
    CRASHED = "crashed"


class FileLocation(StrEnum):
    ABSENT = "absent"
    STAGED = "staged"
    ON_VOLUME = "on_volume"
    DANGLING = "dangling"


class LockState(StrEnum):
    FREE = "free"
    MINE = "mine"
    OTHER = "other"


# --- events ------------------------------------------------------------------

class JobEvent(StrEnum):
    START = "start"
    FINISH = "finish"
    FAIL = "fail"
    CANCEL = "cancel"
    RETRY = "retry"


class PackEvent(StrEnum):
    START = "start"            # clone begins
    CLONED = "cloned"
    DEPS_INSTALLED = "deps_installed"
    FAIL = "fail"
    RETRY = "retry"
    UPDATE = "update"          # a newer version of an unpinned pack


class ComfyEvent(StrEnum):
    FOUND = "found"            # a ComfyUI main.py pid appeared
    RESTART = "restart"        # the user asked for a restart
    EXITED = "exited"          # the process we watch is gone
    TERM_TIMEOUT = "term_timeout"    # SIGTERM ignored for 30 s
    ANSWERED = "answered"      # port 8188 answered
    START_TIMEOUT = "start_timeout"  # no answer within 180 s


S, J = DownloadJobState, JobEvent
JOB_TABLE: dict = {
    (S.QUEUED, J.START): S.RUNNING,
    (S.QUEUED, J.CANCEL): S.CANCELLED,
    (S.RUNNING, J.FINISH): S.DONE,
    (S.RUNNING, J.FAIL): S.FAILED,
    (S.RUNNING, J.CANCEL): S.CANCELLED,
    (S.FAILED, J.RETRY): S.QUEUED,
    (S.CANCELLED, J.RETRY): S.QUEUED,
}

P, PE = PackInstallState, PackEvent
PACK_TABLE: dict = {
    (P.QUEUED, PE.START): P.CLONING,
    (P.CLONING, PE.CLONED): P.INSTALLING_DEPS,
    (P.CLONING, PE.FAIL): P.FAILED,
    (P.INSTALLING_DEPS, PE.DEPS_INSTALLED): P.INSTALLED,
    (P.INSTALLING_DEPS, PE.FAIL): P.FAILED,
    (P.FAILED, PE.RETRY): P.QUEUED,
    (P.INSTALLED, PE.UPDATE): P.QUEUED,
}

C, CE = ComfyProcessState, ComfyEvent
COMFY_TABLE: dict = {
    (C.ABSENT, CE.FOUND): C.RUNNING,
    # Only possible when a launch spec was captured earlier in this container.
    (C.ABSENT, CE.RESTART): C.STARTING,
    (C.RUNNING, CE.RESTART): C.STOPPING,
    (C.RUNNING, CE.EXITED): C.CRASHED,
    (C.STOPPING, CE.EXITED): C.STARTING,
    (C.STOPPING, CE.TERM_TIMEOUT): C.KILLING,
    (C.KILLING, CE.EXITED): C.STARTING,
    (C.STARTING, CE.ANSWERED): C.RUNNING,
    (C.STARTING, CE.EXITED): C.CRASHED,
    (C.STARTING, CE.START_TIMEOUT): C.CRASHED,
    (C.CRASHED, CE.RESTART): C.STARTING,
    (C.CRASHED, CE.FOUND): C.RUNNING,  # someone started it by hand
}
del S, J, P, PE, C, CE


class InvalidTransition(Exception):
    pass


def transition(table: dict, state, event):
    """The only way a stored machine changes state."""
    try:
        return table[(state, event)]
    except KeyError:
        raise InvalidTransition(f"{event} is not allowed in state {state}") from None
