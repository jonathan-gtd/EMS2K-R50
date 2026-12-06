"""Désassembleur C166/C167 minimal, pour suivre le code de l'EMS2000.

Couvre les instructions rencontrées dans le code de calcul (transferts, arithmétique, sauts,
appels, EXTP/EXTS). Les opérandes mémoire 16 bits sont résolus avec les DPP du programme
(DPP0 = 0x1C, DPP1 = 0x24, DPP2 = 0x1D, DPP3 = 0x03), sauf après un EXTP qui impose la page.

Usage : python -I outils/c167.py <image.bin> <début> <fin>
"""
from __future__ import annotations

import struct
import sys

DPP = {0: 0x1C, 1: 0x24, 2: 0x1D, 3: 0x03}
OPS = ["ADD", "ADDC", "SUB", "SUBC", "CMP", "XOR", "AND", "OR"]
CC = ["UC", "NET", "Z", "NZ", "V", "NV", "N", "NN", "C", "NC", "SGT", "SLE", "SLT", "SGE",
      "UGT", "ULE"]
SFR = {0x00: "DPP0", 0x01: "DPP1", 0x02: "DPP2", 0x03: "DPP3", 0x04: "CSP", 0x06: "MDH",
       0x07: "MDL", 0x08: "CP", 0x09: "SP", 0x87: "MDC", 0x88: "PSW", 0x89: "SYSCON",
       0x8E: "ZEROS", 0x8F: "ONES"}

LONG = set()
for row in range(8):
    for col in (2, 3, 4, 5, 6, 7, 0xA):
        LONG.add(row << 4 | col)
LONG |= {0x82, 0x84, 0x86, 0x87, 0x8A, 0x92, 0x94, 0x96, 0x97, 0x9A, 0xA2, 0xA4, 0xA5, 0xA6,
         0xA7, 0xAA, 0xB2, 0xB4, 0xB5, 0xB6, 0xB7, 0xBA, 0xC2, 0xC4, 0xC5, 0xC6, 0xCA, 0xD2,
         0xD4, 0xD5, 0xD6, 0xD7, 0xDA, 0xE2, 0xE4, 0xE6, 0xE7, 0xEA, 0xF2, 0xF3, 0xF4, 0xF6,
         0xF7, 0xFA}


def longueur(op: int) -> int:
    return 4 if op in LONG else 2


def reg(r: int, octet: bool = False) -> str:
    if r >= 0xF0:
        n = r & 0x0F
        return (f"R{'LH'[n & 1]}{n >> 1}" if octet else f"R{n}")
    return SFR.get(r, f"SFR_{0xFE00 + 2 * r:04X}")


def mem(m: int, page: int | None) -> str:
    p = page if page is not None else DPP[m >> 14]
    a = p * 0x4000 + (m & 0x3FFF)
    return f"[0x{a:05X}]"


def rw(n: int) -> str:
    return f"R{n}"


def rb(n: int) -> str:
    return f"R{'LH'[n & 1]}{n >> 1}"


def indir(b1: int, octet: bool) -> str:
    n, mode = b1 >> 4, b1 & 0x0F
    d = rb(n) if octet else rw(n)
    if mode & 0x08 == 0:
        return f"{d},#{mode & 7}"
    i = mode & 3
    return f"{d},[R{i}{'+' if mode & 4 else ''}]"


def desasm(img: bytes, pc: int, page: int | None = None) -> tuple[int, str]:
    """(longueur, texte) de l'instruction à pc. page : page imposée par un EXTP en cours."""
    op = img[pc]
    n = longueur(op)
    b1 = img[pc + 1]
    w = struct.unpack_from("<H", img, pc + 2)[0] if n == 4 else 0
    hi, lo = op >> 4, op & 0x0F
    octet = lo in (1, 3, 5, 7, 9)
    if hi < 8 and lo in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9):
        name = OPS[hi] + ("B" if octet else "")
        if lo in (0, 1):
            f = rb if octet else rw
            return n, f"{name} {f(b1 >> 4)},{f(b1 & 15)}"
        if lo in (2, 3):
            return n, f"{name} {reg(b1, octet)},{mem(w, page)}"
        if lo in (4, 5):
            return n, f"{name} {mem(w, page)},{reg(b1, octet)}"
        if lo == 6:
            return n, f"{name} {reg(b1)},#0x{w:04X}"
        if lo == 7:
            return n, f"{name} {reg(b1, True)},#0x{img[pc + 2]:02X}"
        return n, f"{name} {indir(b1, octet)}"
    if lo == 0xD:
        rel = b1 - 256 if b1 > 127 else b1
        return n, f"JMPR cc_{CC[hi]},0x{pc + 2 + 2 * rel:05X}"
    if lo == 0xE:
        return n, f"BCLR 0x{b1:02X}.{hi}"
    if lo == 0xF:
        return n, f"BSET 0x{b1:02X}.{hi}"
    if lo == 0xB and hi < 8:
        name = ["MUL", "MULU", "PRIOR", "?", "DIV", "DIVU", "DIVL", "DIVLU"][hi]
        if hi >= 4:
            return n, f"{name} R{b1 & 15}"
        return n, f"{name} R{b1 >> 4},R{b1 & 15}"
    if lo == 0xC and hi < 8:
        name = ["ROL", "ROL", "ROR", "ROR", "SHL", "SHL", "SHR", "SHR"][hi]
        if hi & 1:
            return n, f"{name} R{b1 & 15},#{b1 >> 4}"
        return n, f"{name} R{b1 >> 4},R{b1 & 15}"
    if lo == 0xA and hi < 8:
        name = ["BFLDL", "BFLDH", "BCMP", "BMOVN", "BMOV", "BOR", "BAND", "BXOR"][hi]
        return n, f"{name} {img[pc + 1]:02X} {img[pc + 2]:02X} {img[pc + 3]:02X}"
    t = {
        0x80: lambda: f"CMPI1 R{b1 & 15},#{b1 >> 4}",
        0x90: lambda: f"CMPI2 R{b1 & 15},#{b1 >> 4}",
        0xA0: lambda: f"CMPD1 R{b1 & 15},#{b1 >> 4}",
        0xB0: lambda: f"CMPD2 R{b1 & 15},#{b1 >> 4}",
        0x82: lambda: f"CMPI1 {reg(b1)},{mem(w, page)}",
        0x92: lambda: f"CMPI2 {reg(b1)},{mem(w, page)}",
        0xA2: lambda: f"CMPD1 {reg(b1)},{mem(w, page)}",
        0xB2: lambda: f"CMPD2 {reg(b1)},{mem(w, page)}",
        0x86: lambda: f"CMPI1 {reg(b1)},#0x{w:04X}",
        0x96: lambda: f"CMPI2 {reg(b1)},#0x{w:04X}",
        0xA6: lambda: f"CMPD1 {reg(b1)},#0x{w:04X}",
        0xB6: lambda: f"CMPD2 {reg(b1)},#0x{w:04X}",
        0xAC: lambda: f"ASHR R{b1 >> 4},R{b1 & 15}",
        0xBC: lambda: f"ASHR R{b1 & 15},#{b1 >> 4}",
        0x81: lambda: f"NEG R{b1 >> 4}",
        0x91: lambda: f"CPL R{b1 >> 4}",
        0xA1: lambda: f"NEGB {rb(b1 >> 4)}",
        0xB1: lambda: f"CPLB {rb(b1 >> 4)}",
        0x84: lambda: f"MOV [R{b1 & 15}],{mem(w, page)}",
        0x94: lambda: f"MOV {mem(w, page)},[R{b1 & 15}]",
        0xA4: lambda: f"MOVB [R{b1 & 15}],{mem(w, page)}",
        0xB4: lambda: f"MOVB {mem(w, page)},[R{b1 & 15}]",
        0x88: lambda: f"MOV [-R{b1 & 15}],R{b1 >> 4}",
        0x89: lambda: f"MOVB [-R{b1 & 15}],{rb(b1 >> 4)}",
        0x98: lambda: f"MOV R{b1 >> 4},[R{b1 & 15}+]",
        0x99: lambda: f"MOVB {rb(b1 >> 4)},[R{b1 & 15}+]",
        0xA8: lambda: f"MOV R{b1 >> 4},[R{b1 & 15}]",
        0xA9: lambda: f"MOVB {rb(b1 >> 4)},[R{b1 & 15}]",
        0xB8: lambda: f"MOV [R{b1 & 15}],R{b1 >> 4}",
        0xB9: lambda: f"MOVB [R{b1 & 15}],{rb(b1 >> 4)}",
        0xC8: lambda: f"MOV [R{b1 >> 4}],[R{b1 & 15}]",
        0xC9: lambda: f"MOVB [R{b1 >> 4}],[R{b1 & 15}]",
        0xD8: lambda: f"MOV [R{b1 >> 4}+],[R{b1 & 15}]",
        0xD9: lambda: f"MOVB [R{b1 >> 4}+],[R{b1 & 15}]",
        0xE8: lambda: f"MOV [R{b1 >> 4}],[R{b1 & 15}+]",
        0xE9: lambda: f"MOVB [R{b1 >> 4}],[R{b1 & 15}+]",
        0xD4: lambda: f"MOV R{b1 >> 4},[R{b1 & 15}+#0x{w:04X}]",
        0xC4: lambda: f"MOV [R{b1 & 15}+#0x{w:04X}],R{b1 >> 4}",
        0xF4: lambda: f"MOVB {rb(b1 >> 4)},[R{b1 & 15}+#0x{w:04X}]",
        0xE4: lambda: f"MOVB [R{b1 & 15}+#0x{w:04X}],{rb(b1 >> 4)}",
        0xC0: lambda: f"MOVBZ R{b1 >> 4},{rb(b1 & 15)}",
        0xD0: lambda: f"MOVBS R{b1 >> 4},{rb(b1 & 15)}",
        0xC2: lambda: f"MOVBZ {reg(b1)},{mem(w, page)}",
        0xD2: lambda: f"MOVBS {reg(b1)},{mem(w, page)}",
        0xC5: lambda: f"MOVBZ {mem(w, page)},{reg(b1, True)}",
        0xD5: lambda: f"MOVBS {mem(w, page)},{reg(b1, True)}",
        0xC6: lambda: f"SCXT {reg(b1)},#0x{w:04X}",
        0xD6: lambda: f"SCXT {reg(b1)},{mem(w, page)}",
        0xE0: lambda: f"MOV R{b1 & 15},#{b1 >> 4}",
        0xE1: lambda: f"MOVB {rb(b1 & 15)},#{b1 >> 4}",
        0xE6: lambda: f"MOV {reg(b1)},#0x{w:04X}",
        0xE7: lambda: f"MOVB {reg(b1, True)},#0x{img[pc + 2]:02X}",
        0xF0: lambda: f"MOV R{b1 >> 4},R{b1 & 15}",
        0xF1: lambda: f"MOVB {rb(b1 >> 4)},{rb(b1 & 15)}",
        0xF2: lambda: f"MOV {reg(b1)},{mem(w, page)}",
        0xF3: lambda: f"MOVB {reg(b1, True)},{mem(w, page)}",
        0xF6: lambda: f"MOV {mem(w, page)},{reg(b1)}",
        0xF7: lambda: f"MOVB {mem(w, page)},{reg(b1, True)}",
        0x8A: lambda: f"JB 0x{b1:02X}.{img[pc + 3] >> 4},0x{pc + 4 + 2 * ((img[pc + 2] ^ 0x80) - 0x80):05X}",
        0x9A: lambda: f"JNB 0x{b1:02X}.{img[pc + 3] >> 4},0x{pc + 4 + 2 * ((img[pc + 2] ^ 0x80) - 0x80):05X}",
        0xAA: lambda: f"JBC 0x{b1:02X}.{img[pc + 3] >> 4},0x{pc + 4 + 2 * ((img[pc + 2] ^ 0x80) - 0x80):05X}",
        0xBA: lambda: f"JNBS 0x{b1:02X}.{img[pc + 3] >> 4},0x{pc + 4 + 2 * ((img[pc + 2] ^ 0x80) - 0x80):05X}",
        0xBB: lambda: f"CALLR 0x{pc + 2 + 2 * ((b1 ^ 0x80) - 0x80):05X}",
        0xCA: lambda: f"CALLA cc_{CC[b1 >> 4]},0x{w:04X}",
        0xEA: lambda: f"JMPA cc_{CC[b1 >> 4]},0x{w:04X}",
        0xDA: lambda: f"CALLS 0x{b1:02X},0x{w:04X}",
        0xFA: lambda: f"JMPS 0x{b1:02X},0x{w:04X}",
        0x9C: lambda: f"JMPI cc_{CC[b1 >> 4]},[R{b1 & 15}]",
        0xAB: lambda: f"CALLI cc_{CC[b1 >> 4]},[R{b1 & 15}]",
        0xE2: lambda: f"PCALL {reg(b1)},0x{w:04X}",
        0xEC: lambda: f"PUSH {reg(b1)}",
        0xFC: lambda: f"POP {reg(b1)}",
        0xCB: lambda: "RET",
        0xDB: lambda: "RETS",
        0xFB: lambda: "RETI",
        0xEB: lambda: f"RETP {reg(b1)}",
        0xCC: lambda: "NOP",
        0x9B: lambda: f"TRAP #{b1 >> 1}",
        0xD7: lambda: f"{['EXTS', 'EXTP', 'EXTSR', 'EXTPR'][b1 >> 6]} #0x{w:04X},#{((b1 >> 4) & 3) + 1}",
        0xDC: lambda: f"{['EXTS', 'EXTP', 'EXTSR', 'EXTPR'][b1 >> 6]} R{b1 & 15},#{((b1 >> 4) & 3) + 1}",
        0xD1: lambda: f"{'EXTR' if b1 & 0x80 else 'ATOMIC'} #{((b1 >> 4) & 3) + 1}",
    }.get(op)
    if t:
        return n, t()
    return n, f"DB 0x{op:02X},0x{b1:02X}"


def listing(img: bytes, debut: int, fin: int):
    """Liste (adresse, octets, texte), en suivant les EXTP #page pour résoudre les adresses."""
    pc = debut
    page, reste = None, 0
    while pc < fin:
        n, txt = desasm(img, pc, page if reste else None)
        yield pc, img[pc:pc + n], txt
        if reste:
            reste -= 1
            if not reste:
                page = None
        if img[pc] == 0xD7 and (img[pc + 1] >> 6) == 1:  # EXTP #page,#n
            page, reste = struct.unpack_from("<H", img, pc + 2)[0] & 0x3FF, ((img[pc + 1] >> 4) & 3) + 1
        pc += n


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    for a, o, t in listing(data, int(sys.argv[2], 0), int(sys.argv[3], 0)):
        print(f"{a:05X}  {o.hex(' '):12}  {t}")
