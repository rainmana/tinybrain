#!/usr/bin/env python3
"""Linux diagnostic launcher: deny non-Unix sockets before exec.

Fails closed if libseccomp or any rule cannot be installed. Pair with strace
to distinguish zero attempts from blocked attempts. Not a portable product sandbox.
"""
import ctypes
import ctypes.util
import errno
import os
import sys

path = ctypes.util.find_library('seccomp')
if not path:
    raise SystemExit('network denial unavailable: libseccomp not installed')
lib = ctypes.CDLL(path, use_errno=True)
lib.seccomp_init.argtypes = [ctypes.c_uint32]
lib.seccomp_init.restype = ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
class ArgCmp(ctypes.Structure):
    _fields_ = [('arg', ctypes.c_uint), ('op', ctypes.c_int),
                ('datum_a', ctypes.c_uint64), ('datum_b', ctypes.c_uint64)]
lib.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                      ctypes.c_uint, ctypes.POINTER(ArgCmp)]
lib.seccomp_rule_add_array.restype = ctypes.c_int
lib.seccomp_load.argtypes = [ctypes.c_void_p]
lib.seccomp_load.restype = ctypes.c_int
lib.seccomp_release.argtypes = [ctypes.c_void_p]
ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
if not ctx:
    raise SystemExit('seccomp_init failed')
try:
    # Tokio uses an AF_UNIX socketpair for local signal handling. It is not
    # outbound traffic. Disallow all other domains, including IPv4/6/packet.
    condition = ArgCmp(0, 1, 1, 0)  # arg0 != AF_UNIX; SCMP_CMP_NE = 1
    for name in ('socket', 'socketpair'):
        nr = lib.seccomp_syscall_resolve_name(name.encode())
        if nr < 0 or lib.seccomp_rule_add_array(ctx, 0x00050000 | errno.EPERM, nr, 1, ctypes.byref(condition)) != 0:
            raise SystemExit(f'cannot install network denial: {name}')
    # io_uring can issue socket/connect operations without the corresponding
    # synchronous syscalls appearing in a network-only strace.
    ring = lib.seccomp_syscall_resolve_name(b'io_uring_setup')
    if ring < 0 or lib.seccomp_rule_add_array(ctx, 0x00050000 | errno.EPERM, ring, 0, None) != 0:
        raise SystemExit('cannot install io_uring denial')
    if lib.seccomp_load(ctx) != 0:
        raise SystemExit('cannot load seccomp network denial')
finally:
    lib.seccomp_release(ctx)
if len(sys.argv) < 2:
    raise SystemExit('usage: deny_network.py COMMAND [ARGS...]')
os.closerange(3, 65536)  # no inherited connected descriptors
os.execvp(sys.argv[1], sys.argv[1:])
