"use client";

// ---------------------------------------------------------------------------
// Confetti — a dependency-free canvas burst for the "perfect day" moment.
//
// Colours are read from the live design tokens, so the celebration matches
// whichever theme is active (Midnight or light). The overlay is inert
// (pointer-events: none) and unmounts itself after `duration` ms.
// ---------------------------------------------------------------------------

import { useEffect, useRef } from "react";

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  rot: number;
  vr: number;
  size: number;
  color: string;
  shape: "rect" | "circle";
}

const TOKENS = ["--brand", "--accent", "--success", "--warning", "--info"];

function readColors(): string[] {
  const styles = getComputedStyle(document.documentElement);
  const colors = TOKENS.map((t) => styles.getPropertyValue(t).trim()).filter(
    Boolean,
  );
  return colors.length ? colors : ["#35c9a5", "#a78bfa"];
}

export default function Confetti({ duration = 2400 }: { duration?: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const resize = () => {
      canvas.width = Math.floor(window.innerWidth * dpr);
      canvas.height = Math.floor(window.innerHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const colors = readColors();
    const originX = window.innerWidth / 2;
    const originY = window.innerHeight * 0.32;

    const particles: Particle[] = Array.from({ length: 140 }, (_, i) => {
      const angle = (-Math.PI / 2) + (Math.random() - 0.5) * Math.PI * 1.15;
      const speed = 7 + Math.random() * 11;
      return {
        x: originX + (Math.random() - 0.5) * 80,
        y: originY + (Math.random() - 0.5) * 30,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        rot: Math.random() * Math.PI,
        vr: (Math.random() - 0.5) * 0.35,
        size: 5 + Math.random() * 7,
        color: colors[i % colors.length],
        shape: Math.random() < 0.3 ? "circle" : "rect",
      };
    });

    const start = performance.now();
    let frame = 0;

    const tick = (now: number) => {
      const elapsed = now - start;
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

      for (const p of particles) {
        p.vy += 0.32; // gravity
        p.vx *= 0.99;
        p.x += p.vx;
        p.y += p.vy;
        p.rot += p.vr;

        const fade = Math.max(0, 1 - elapsed / duration);
        if (fade <= 0) continue;

        ctx.save();
        ctx.globalAlpha = fade;
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.color;
        if (p.shape === "circle") {
          ctx.beginPath();
          ctx.arc(0, 0, p.size / 2, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.66);
        }
        ctx.restore();
      }

      if (elapsed < duration) {
        frame = requestAnimationFrame(tick);
      } else {
        ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      }
    };
    frame = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    };
  }, [duration]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      className="pointer-events-none fixed inset-0 z-[110]"
    />
  );
}
