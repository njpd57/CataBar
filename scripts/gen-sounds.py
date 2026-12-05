#!/usr/bin/env python3
"""Genera el tema de sonidos «catadesk» (data/sounds/catadesk).

Sonidos cortos al estilo de Catalina, sintetizados aquí mismo (sin muestras de
Apple ni de nadie: son míos y van con la licencia del proyecto). Los nombres
son los del estándar freedesktop, así que también los usan las apps GTK a
través de libcanberra; los que empiezan con «catadesk-» son propios.

    python3 scripts/gen-sounds.py          # vuelve a escribir los .wav

Es determinista (semilla fija): correrlo de nuevo da los mismos archivos.
"""

import math
import os
import random
import struct
import wave

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "sounds", "catadesk")


# --- piezas ------------------------------------------------------------------

def silence(sec):
    return [0.0] * int(sec * SR)


def mix(dst, src, at=0.0, gain=1.0):
    i0 = int(at * SR)
    if len(dst) < i0 + len(src):
        dst.extend([0.0] * (i0 + len(src) - len(dst)))
    for i, v in enumerate(src):
        dst[i0 + i] += v * gain
    return dst


def partial(freq, sec, tau, amp=1.0, attack=0.002, glide_to=None):
    """Una senoidal con ataque corto y caída exponencial (tau en segundos).
    glide_to: frecuencia final (barrido exponencial)."""
    n = int(sec * SR)
    out, phase = [], 0.0
    for i in range(n):
        t = i / SR
        f = freq if glide_to is None else freq * (glide_to / freq) ** (i / n)
        phase += 2 * math.pi * f / SR
        env = min(1.0, t / attack) * math.exp(-t / tau)
        out.append(amp * env * math.sin(phase))
    return out


def noise(sec, rng):
    return [rng.uniform(-1, 1) for _ in range(int(sec * SR))]


def lowpass(x, fc_start, fc_end=None):
    """Filtro de un polo; la frecuencia de corte puede barrer de fc_start a fc_end."""
    out, y = [], 0.0
    n = max(1, len(x))
    for i, v in enumerate(x):
        fc = fc_start if fc_end is None else fc_start * (fc_end / fc_start) ** (i / n)
        a = 1 - math.exp(-2 * math.pi * fc / SR)
        y += a * (v - y)
        out.append(y)
    return out


def highpass(x, fc):
    low = lowpass(x, fc)
    return [a - b for a, b in zip(x, low)]


def envelope(x, attack, tau):
    return [v * min(1.0, (i / SR) / attack) * math.exp(-(i / SR) / tau) for i, v in enumerate(x)]


def fade_out(x, sec=0.01):
    n = min(len(x), int(sec * SR))
    for i in range(n):
        x[len(x) - n + i] *= 1 - i / n
    return x


def normalize(x, peak):
    m = max(abs(v) for v in x) or 1.0
    return [v * peak / m for v in x]


# --- sonidos -----------------------------------------------------------------

def pop():
    """El «pop» de las teclas de volumen: un golpecito de madera, grave y corto."""
    body = partial(1100, 0.07, 0.014, glide_to=420, attack=0.0008)
    knock = partial(2300, 0.02, 0.003, amp=0.25, attack=0.0003)
    return normalize(mix(body, knock), 0.55)


def tink():
    """Alerta: un «tink» metálico, agudo y breve."""
    x = partial(2637, 0.45, 0.09, attack=0.0008)
    mix(x, partial(5274, 0.3, 0.045, amp=0.35, attack=0.0005))
    mix(x, partial(7393, 0.2, 0.022, amp=0.18, attack=0.0005))
    return normalize(fade_out(x), 0.6)


def chime(notes, gap=0.07, tau=0.32, length=1.1):
    """Campanita de vidrio: cada nota con un sobretono inarmónico (2,76×)."""
    x = silence(0.01)
    for k, f in enumerate(notes):
        tone = partial(f, length, tau, attack=0.002)
        mix(tone, partial(f * 2.76, length * 0.6, tau * 0.35, amp=0.22, attack=0.001))
        mix(tone, partial(f * 2, length * 0.8, tau * 0.6, amp=0.12, attack=0.002))
        mix(x, tone, at=k * gap)
    return normalize(fade_out(x, 0.05), 0.5)


def power_chime():
    """Al enchufar el cargador: una sola nota limpia y brillante."""
    x = partial(1318.5, 1.0, 0.28, attack=0.003)
    mix(x, partial(2637, 0.7, 0.16, amp=0.35, attack=0.002))
    mix(x, partial(3955.5, 0.5, 0.08, amp=0.12, attack=0.002))
    return normalize(fade_out(x, 0.05), 0.5)


def shutter(rng):
    """El obturador: dos clics secos con un golpe grave."""
    def click(gain):
        n = highpass(envelope(noise(0.03, rng), 0.0005, 0.004), 1500)
        thump = partial(140, 0.04, 0.008, amp=0.5, attack=0.0005)
        return [v * gain for v in mix(n, thump)]
    x = silence(0.01)
    mix(x, click(1.0), at=0.0)
    mix(x, envelope(lowpass(noise(0.08, rng), 2500), 0.01, 0.03), at=0.02, gain=0.12)
    mix(x, click(0.8), at=0.11)
    return normalize(fade_out(x), 0.7)


def crumple(rng, sec, rate, rustle=0.08, seed_env=(0.08, 0.6)):
    """Papel arrugado: muchos crujidos cortos al azar sobre un roce suave."""
    rise, fall_at = seed_env
    x = silence(sec)
    t = 0.0
    while t < sec:
        t += rng.expovariate(rate)
        if t >= sec:
            break
        env = min(1.0, t / rise) * (1.0 if t < fall_at * sec else max(0.0, (sec - t) / (sec * (1 - fall_at))))
        burst = envelope(noise(rng.uniform(0.002, 0.009), rng), 0.0003, rng.uniform(0.001, 0.004))
        burst = highpass(burst, rng.uniform(1200, 4000))
        mix(x, burst, at=t, gain=env * rng.uniform(0.3, 1.0))
    bed = lowpass(noise(sec, rng), 1800)
    bed = [v * min(1.0, (i / SR) / rise) * max(0.0, 1 - (i / SR) / sec) for i, v in enumerate(bed)]
    mix(x, bed, gain=rustle)
    return normalize(fade_out(x, 0.04), 0.6)


def whoosh(rng, sec=0.38):
    """«Puf» al quitar algo del dock: un soplido que se apaga."""
    x = lowpass(noise(sec, rng), 3500, 250)
    x = envelope(x, 0.02, 0.11)
    mix(x, partial(95, sec, 0.08, amp=0.25, attack=0.01))
    return normalize(fade_out(x, 0.03), 0.55)


def build():
    rng = random.Random(1015)          # 10.15, Catalina
    sounds = {
        "audio-volume-change": pop(),
        "bell": tink(),
        "message-new-instant": chime([1568.0, 2349.3]),
        "complete": chime([1318.5, 1975.5], gap=0.09),
        "power-plug": power_chime(),
        "screen-capture": shutter(rng),
        "trash-empty": crumple(rng, 0.85, 140),
        "catadesk-trash-move": crumple(rng, 0.32, 90, rustle=0.12, seed_env=(0.03, 0.4)),
        "catadesk-poof": whoosh(rng),
    }
    return sounds


# Otros nombres freedesktop que suenan igual (enlaces, no copias).
ALIASES = {
    "dialog-warning": "bell",
    "dialog-error": "bell",
    "message": "message-new-instant",
    "camera-shutter": "screen-capture",
}


def write_wav(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32767))
                               for v in samples))


INDEX = """[Sound Theme]
Name=CataDesk
Comment=Sonidos del sistema de CataDesk, al estilo de macOS Catalina
Inherits=freedesktop
Directories=stereo

[stereo]
OutputProfile=stereo
"""


def main():
    os.makedirs(os.path.join(OUT, "stereo"), exist_ok=True)
    with open(os.path.join(OUT, "index.theme"), "w") as f:
        f.write(INDEX)
    for name, samples in build().items():
        path = os.path.join(OUT, "stereo", name + ".wav")
        write_wav(path, samples)
        print(f"{name:24s} {len(samples) / SR:4.2f} s")
    for alias, target in ALIASES.items():
        link = os.path.join(OUT, "stereo", alias + ".wav")
        if os.path.lexists(link):
            os.unlink(link)
        os.symlink(target + ".wav", link)


if __name__ == "__main__":
    main()
