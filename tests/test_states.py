"""Every state x event pair of each stored machine, against its table."""
import itertools

import pytest

from aio.states import (COMFY_TABLE, JOB_TABLE, PACK_TABLE, ComfyEvent, ComfyProcessState,
                        DownloadJobState as J, InvalidTransition, JobEvent, PackEvent,
                        PackInstallState as P, transition)

S = ComfyProcessState
JOB_EXPECTED = {
    (J.QUEUED, JobEvent.START): J.RUNNING, (J.QUEUED, JobEvent.CANCEL): J.CANCELLED,
    (J.RUNNING, JobEvent.FINISH): J.DONE, (J.RUNNING, JobEvent.FAIL): J.FAILED,
    (J.RUNNING, JobEvent.CANCEL): J.CANCELLED,
    (J.FAILED, JobEvent.RETRY): J.QUEUED, (J.CANCELLED, JobEvent.RETRY): J.QUEUED,
}
PACK_EXPECTED = {
    (P.QUEUED, PackEvent.START): P.CLONING, (P.CLONING, PackEvent.CLONED): P.INSTALLING_DEPS,
    (P.CLONING, PackEvent.FAIL): P.FAILED, (P.INSTALLING_DEPS, PackEvent.DEPS_INSTALLED): P.INSTALLED,
    (P.INSTALLING_DEPS, PackEvent.FAIL): P.FAILED, (P.FAILED, PackEvent.RETRY): P.QUEUED,
    (P.INSTALLED, PackEvent.UPDATE): P.QUEUED,
}
E = ComfyEvent
COMFY_EXPECTED = {
    (S.ABSENT, E.FOUND): S.RUNNING, (S.ABSENT, E.RESTART): S.STARTING,
    (S.RUNNING, E.RESTART): S.STOPPING, (S.RUNNING, E.EXITED): S.CRASHED,
    (S.STOPPING, E.EXITED): S.STARTING, (S.STOPPING, E.TERM_TIMEOUT): S.KILLING,
    (S.KILLING, E.EXITED): S.STARTING,
    (S.STARTING, E.ANSWERED): S.RUNNING, (S.STARTING, E.EXITED): S.CRASHED,
    (S.STARTING, E.START_TIMEOUT): S.CRASHED,
    (S.CRASHED, E.RESTART): S.STARTING, (S.CRASHED, E.FOUND): S.RUNNING,
}
CASES = [(JOB_TABLE, JOB_EXPECTED, s, e) for s, e in itertools.product(J, JobEvent)]
CASES += [(PACK_TABLE, PACK_EXPECTED, s, e) for s, e in itertools.product(P, PackEvent)]
CASES += [(COMFY_TABLE, COMFY_EXPECTED, s, e) for s, e in itertools.product(S, ComfyEvent)]


@pytest.mark.parametrize("table,expected,state,event", CASES,
                         ids=[f"{type(s).__name__}-{s}-{e}" for _, _, s, e in CASES])
def test_every_pair(table, expected, state, event):
    if (state, event) in expected:
        assert transition(table, state, event) is expected[(state, event)]
    else:
        with pytest.raises(InvalidTransition):
            transition(table, state, event)


@pytest.mark.parametrize("table,states", [(JOB_TABLE, J), (PACK_TABLE, P), (COMFY_TABLE, S)])
def test_every_non_final_state_has_an_exit(table, states):
    finals = {J.DONE, P.INSTALLED}
    for s in states:
        if s not in finals:
            assert any(k[0] is s for k in table), s
