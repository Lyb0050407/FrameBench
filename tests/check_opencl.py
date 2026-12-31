"""Optional OpenCL C cross-check. Run from the repository root on Windows."""
import ctypes as c
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from framebench import reference, compare, load

lib = c.WinDLL('OpenCL.dll')
P, I, U, Z = c.c_void_p, c.c_int, c.c_uint, c.c_size_t
R = c.byref

def call(name, *args, handle=False):
    fn = getattr(lib, 'cl' + name)
    fn.restype = P if handle else I
    err = I()
    if handle:
        result = P(fn(*args, R(err)))
        code = err.value
    else:
        result = code = fn(*args)
    if code:
        raise RuntimeError(f'{name} returned {code}')
    return result

platform, device = P(), P()
call('GetPlatformIDs', 1, R(platform), None)
call('GetDeviceIDs', platform, c.c_ulonglong(0xffffffff), 1, R(device), None)
context = call('CreateContext', None, 1, R(device), None, None, handle=True)
queue = call('CreateCommandQueue', context, device, c.c_ulonglong(0), handle=True)
source = ('#pragma OPENCL EXTENSION cl_khr_fp64 : enable\n#define FB_MEM __global\n'
          + Path('src/stats.c').read_text(encoding='utf-8-sig') + '''
__kernel void run(__global double *v, unsigned n, __global double *out) {
    out[5] = fb_stats(v, n, out);
}''')
program = call('CreateProgramWithSource', context, 1, R(c.c_char_p(source.encode())), None, handle=True)
try:
    call('BuildProgram', program, 1, R(device), None, None, None)
except RuntimeError:
    log = c.create_string_buffer(8192)
    call('GetProgramBuildInfo', program, device, 0x1183, Z(len(log)), log, None)
    print(log.value.decode(errors='replace'))
    raise
kernel = call('CreateKernel', program, b'run', handle=True)

def run(values):
    data = (c.c_double * max(1,len(values)))(*values)
    out = (c.c_double * 6)()
    a = call('CreateBuffer', context, c.c_ulonglong(33), Z(c.sizeof(data)), R(data), handle=True)
    b = call('CreateBuffer', context, c.c_ulonglong(1), Z(c.sizeof(out)), None, handle=True)
    try:
        for i, arg in enumerate([a,U(len(values)),b]):
            call('SetKernelArg', kernel, i, Z(c.sizeof(arg)), R(arg))
        call('EnqueueNDRangeKernel', queue, kernel, 1, None, R(Z(1)), None, 0, None, None)
        call('EnqueueReadBuffer', queue, b, 1, Z(0), Z(c.sizeof(out)), R(out), 0, None, None)
        if out[5]:
            raise ValueError(out[5])
        return list(out[:5])
    finally:
        call('ReleaseMemObject', a)
        call('ReleaseMemObject', b)

def checked(values):
    result = run(values)
    for x,y in zip(result,reference(values)):
        assert math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-10), (x,y)
    return result

rng = random.Random(42)
for count in [1,2,3,5,8,100,200,600,1024]:
    checked([rng.uniform(.01,3000) for _ in range(count)])
    checked([1.0]*count)
for bad in [[], [0], [-1], [float('nan')], [float('inf')]]:
    try:
        run(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
if len(sys.argv)==3:
    print(compare(load(sys.argv[1]),load(sys.argv[2]),30,checked))
print('OpenCL C cross-check passed')
for name,obj in [('Kernel',kernel),('Program',program),('CommandQueue',queue),('Context',context)]:
    call('Release'+name,obj)
