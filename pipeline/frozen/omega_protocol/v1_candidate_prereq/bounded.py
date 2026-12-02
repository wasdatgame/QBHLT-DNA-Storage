"""Executable finite-period certificate for the exact uint32 transform in xs32."""
def step(x):
    x ^= (x << 13) & 0xffffffff
    x ^= x >> 17
    return x ^ ((x << 5) & 0xffffffff)
def apply(basis,x):
    v=0
    for i,col in enumerate(basis):
        if x & (1<<i): v ^= col
    return v
def power(n):
    t=[step(1<<i) for i in range(32)]; x=1
    while n:
        if n&1:x=apply(t,x)
        t=[apply(t,v) for v in t]; n//=2
    return x
period=2**32-1
factors=[3,5,17,257,65537]
assert period==3*5*17*257*65537 and power(period)==1 and all(power(period//p)!=1 for p in factors)
# The orbit of 1 exhausts every nonzero state. Every residue mod 288/864
# is drawn within one cycle, including after the native zero-to-one repair.

