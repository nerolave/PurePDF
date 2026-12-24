"""Step 97, 34/B03 and 54/B07: the named pipes of the editor belong to one account of one PC.

No second Windows account exists here: the rights are read on the live pipe, and « another account »
is played by changing the identity a side believes it has (``_own_sid``)."""

from __future__ import annotations

import os
import threading
import time

import pytest

import app.window as appwin

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the window of the editor is a Windows one")

OTHER = "S-1-5-21-1-2-3-1001"


@pytest.fixture
def address(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))
    return appwin.instance_address()


@pytest.fixture
def holder(address):
    held = appwin._Instance(address)
    assert held.claim()
    held.got = []
    held.deliver_to(held.got.append)
    yield held
    held.close()


def _rights(handle: int) -> str:
    """The owner and the rights of a pipe, in the text form of Windows."""
    ctypes, advapi, kernel = appwin._security_api()
    owner, dacl, descriptor, text = (ctypes.c_void_p() for _ in range(4))
    advapi.GetSecurityInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32] + [ctypes.c_void_p] * 5
    assert not advapi.GetSecurityInfo(handle, 6, 1 | 4, ctypes.byref(owner), None, ctypes.byref(dacl), None,
                                      ctypes.byref(descriptor))
    advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    assert advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, 1 | 4, ctypes.byref(text), None)
    try:
        return ctypes.wstring_at(text.value)
    finally:
        kernel.LocalFree(text)
        kernel.LocalFree(descriptor)


def test_only_the_account_of_the_window_has_rights_on_the_pipe(holder):
    import re

    me = appwin._own_sid()
    assert me.startswith("S-1-5-21-") or me.startswith("S-1-12-")
    text = _rights(holder._listener._listener._handle_queue[0])
    entries = re.findall(r"\(([^)]*)\)", text)
    assert text.startswith("O:" + me) or "O:LA" in text  # the built-in administrator has a short name
    assert len(entries) == 1 and entries[0].startswith("A;;FA;;;"), text
    assert "D:P" in text  # nothing inherited


def test_the_pipe_takes_no_client_of_the_network(address, holder):
    """The same pipe by the address of the network: for Windows, a client of another PC."""
    from multiprocessing.connection import Client

    assert appwin.hand_over(address, None)  # reached from this PC
    with pytest.raises(OSError):
        Client(address.replace("\\\\.\\", "\\\\127.0.0.1\\"), family="AF_PIPE").close()
    assert holder.got == [None]


def test_every_instance_of_the_pipe_has_the_same_rights(address, holder):
    """``accept`` makes a new instance after each launch: the second launch meets a later one."""
    for n in range(3):
        assert appwin.hand_over(address, None)
        text = _rights(holder._listener._listener._handle_queue[-1])
        assert text.count("(") == 1, text


def test_a_name_taken_by_another_account_gets_no_path(address, holder, monkeypatch):
    real = appwin._own_sid
    monkeypatch.setattr(appwin, "_own_sid", lambda: OTHER)
    assert not appwin.hand_over(address, "C:/dossier/exemple.pdf", wait=1)
    monkeypatch.setattr(appwin, "_own_sid", real)
    time.sleep(0.2)
    assert holder.got == []


def test_a_gathering_keeps_its_files_when_another_account_took_the_name(monkeypatch, tmp_path, address):
    held = appwin._Instance(appwin.gather_address())
    assert held.claim()
    got = []
    held.deliver_to(got.append)
    try:
        real = appwin._reach
        monkeypatch.setattr(appwin, "_pipe_owner", lambda _handle: OTHER)
        monkeypatch.setattr(appwin, "_reach", lambda a, _wait: real(a, 1.0))
        files = [str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")]
        start = time.monotonic()
        assert appwin.gather(files) == files  # done here, alone: nothing was given
        assert time.monotonic() - start < 10
        assert got == []
    finally:
        monkeypatch.undo()
        held.close()


def test_the_holder_of_the_name_cannot_act_as_the_one_who_connects(address):
    """A pipe server may take the identity of its client, unless the client forbids it."""
    import ctypes
    import _winapi

    handle = appwin._new_pipe(address, True)
    levels = []
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentThread.restype = ctypes.c_void_p
    advapi.OpenThreadToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p]
    advapi.ImpersonateNamedPipeClient.argtypes = [ctypes.c_void_p]
    advapi.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32,
                                           ctypes.c_void_p]

    def serve():
        over = _winapi.ConnectNamedPipe(handle, overlapped=True)
        _winapi.WaitForMultipleObjects([over.event], False, 5000)
        read, _ = _winapi.ReadFile(handle, 1024, overlapped=True)
        read.GetOverlappedResult(True)
        if not advapi.ImpersonateNamedPipeClient(handle):
            levels.append(("refused", ctypes.get_last_error()))
            return
        try:
            token, level, size = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.c_uint32()
            assert advapi.OpenThreadToken(kernel.GetCurrentThread(), 0x8, True, ctypes.byref(token))
            assert advapi.GetTokenInformation(token, 9, ctypes.byref(level), 4, ctypes.byref(size))
            levels.append(level.value)
            _winapi.CloseHandle(token.value)
        finally:
            advapi.RevertToSelf()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        conn = appwin._reach(address, 5)
        conn.send_bytes(b"x")
        thread.join(10)
        conn.close()
    finally:
        _winapi.CloseHandle(handle)
    assert levels == [1]  # SecurityIdentification: 2 would let it act as the user
