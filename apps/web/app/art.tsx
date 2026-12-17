import { useEffect, useRef } from "react";
import { scaleLinear } from "d3-scale";
export function Art({ index = -1 }: { index?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current!.getContext("2d")!,
      hero = index < 0,
      w = hero ? 900 : 160,
      h = hero ? 360 : 160;
    c.scale(1, 1);
    c.setTransform(2, 0, 0, 2, 0, 0);
    let seed = 885 + index;
    function rand() {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    }
    const { sin, cos, PI } = Math;
    function dot(x: number, y: number, r: number, color: string) {
      c.fillStyle = color;
      c.beginPath();
      c.arc(x, y, r, 0, PI * 2);
      c.fill();
    }
    function glow(x: number, y: number, r: number, color: string) {
      const g = c.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, color);
      g.addColorStop(1, "transparent");
      c.fillStyle = g;
      c.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    c.globalCompositeOperation = "source-over";
    c.fillStyle = "#0e0e0e";
    c.fillRect(0, 0, w, h);
    c.globalCompositeOperation = "lighter";
    let hue = [213, 200, 29, 205, 17, 215, 43, 219][index % 8] || 214;
    glow(w * 0.5, h * 0.52, w * 0.48, "hsla(" + hue + ",90%,42%,.32)");
    for (let i = 0; i < (hero ? 2400 : 300); i++)
      dot(
        rand() * w,
        rand() * h,
        rand() ** 4 * 1 + 0.2,
        "rgba(174,213,255," + rand() * 0.6 + ")",
      );
    if (hero) {
      const color = scaleLinear<string>()
        .domain([0, 0.24, 0.49, 0.75, 1])
        .range(["#606060", "#737373", "#b0b0b0", "#818181", "#808080"]);
      const grad = c.createLinearGradient(0, 0, w, 0);
      for (let j = 0; j <= 20; j++) grad.addColorStop(j / 20, color(j / 20));
      for (let k = 0; k < 4; k++) {
        function y(x: number, t: number) {
          let u = x / w;
          return (
            180 +
            (68 + k * 6) * sin(7.6 * u + k * 1.62 + t * 1.2) +
            42 * sin(3 * u + k + t * 2.5) +
            12 * sin(14 * u + t * 4 + k) +
            t * 32 -
            16
          );
        }
        for (let j = 0; j < 108; j++) {
          let t = j / 108;
          c.beginPath();
          for (let x = -2; x <= w + 2; x += 2) c.lineTo(x, y(x, t));
          c.strokeStyle = grad;
          c.lineWidth = 0.55;
          c.globalAlpha = 0.11 + rand() ** 6 * 0.34;
          c.stroke();
          c.globalAlpha = 1;
          for (let a = 0; a < 95; a++) {
            const x = rand() * w;
            dot(
              x,
              y(x, t) + (rand() - 0.5) * rand() ** 4 * 55,
              rand() ** 4 * 1 + 0.23,
              color(x / w),
            );
          }
        }
        for (let i = 0; i < 10; i++) {
          let x = rand() * w,
            Y = y(x, rand()),
            r = rand() * 2.5 + 1;
          glow(x, Y, 8 * r, color(x / w));
          dot(x, Y, r, "#eeeeee");
        }
      }
    } else {
      c.translate(80, 80);
      c.rotate([-0.45, 0.5, -0.6, 0.6, 0.32, -0.38, 0.3, 0.4][index % 8]);
      let col = (a: number, l = 60) =>
        "hsla(" + hue + ",98%," + l + "%," + a + ")";
      if (index % 8 === 0) {
        for (let i = 0; i < 8800; i++) {
          let a = rand() * 6.28,
            b = rand() * 3.14,
            r = 50 + 6 * sin(7 * a + b * 3) + 5 * cos(9 * b);
          dot(
            r * cos(a) * sin(b),
            r * cos(b),
            rand() * 1.1,
            col(0.3 + sin(a) * 0.25, 70),
          );
        }
      } else if (index % 8 === 1) {
        for (let i = 0; i < 6; i++) {
          c.rotate(PI / 6);
          c.beginPath();
          c.ellipse(0, 0, 62, 20, 0, 0, 7);
          c.strokeStyle = col(0.9, 75);
          c.lineWidth = 1.7;
          c.stroke();
          dot(61, 0, 4, "white");
          glow(61, 0, 20, col(0.9));
        }
        glow(0, 0, 42, col(1));
        dot(0, 0, 9, "white");
      } else if (index % 8 === 2) {
        for (let i = 0; i < 9000; i++) {
          let r = rand() * 86,
            a = r * 0.073 + rand() ** 2 * 0.9 + Math.floor(rand() * 3) * 2.094;
          dot(
            cos(a) * r,
            sin(a) * r * 0.58,
            rand() * 1.25,
            col(rand() * 0.65, 65),
          );
        }
        glow(0, 0, 40, "#a2a2a2");
        glow(0, 0, 20, "white");
      } else if (index % 8 === 3) {
        for (let j = -90; j < 91; j += 4) {
          let x = 32 * sin(j * 0.06);
          c.fillStyle = col(0.6);
          c.fillRect(-x, j, x * 2, 1.6);
          for (let k of [-1, 1]) dot(k * x, j, 3.6, col(0.9, 69));
        }
      } else if (index === 4) {
        for (let i = 0; i < 1400; i++) {
          c.rotate(PI / 700);
          c.fillStyle = col(rand() * 0.7);
          c.fillRect(20 + rand() * 8, 0, rand() * 40, 0.8);
        }
        dot(0, 0, 19, "#000");
        glow(17, -10, 8, "white");
      } else if (index === 5) {
        c.rotate(0.38);
        for (let i = -2; i <= 2; i++)
          for (let j = -2; j <= 2; j++) {
            const x = i * 19 - j * 9,
              y = j * 17 + i * 5;
            c.strokeStyle = col(0.55);
            c.strokeRect(x, y, 15, 15);
            c.fillStyle = col(rand() * 0.9);
            c.fillRect(x + 2, y + 2, 12, 12);
          }
      } else if (index === 6) {
        for (let j = 0; j < 85; j++) {
          c.rotate(0.074);
          c.beginPath();
          c.ellipse(34, 0, 32, 16, 0, 0, 7);
          c.strokeStyle = col(0.5);
          c.lineWidth = 0.8;
          c.stroke();
        }
      } else {
        for (let j = 0; j < 38; j++) {
          c.beginPath();
          for (let i = -85; i < 85; i += 2)
            c.lineTo(
              i,
              2 * j -
                37 +
                23 * sin(i * 0.05 + j * 0.05) +
                10 * cos(i * 0.09 - j * 0.05),
            );
          c.strokeStyle = col(0.8);
          c.lineWidth = 1;
          c.stroke();
        }
      }
    }
  }, [index]);
  return (
    <canvas
      aria-hidden
      ref={ref}
      width={index < 0 ? 1800 : 320}
      height={index < 0 ? 720 : 320}
    />
  );
}
