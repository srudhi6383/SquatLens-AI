
import { useEffect, useRef } from "react";
import type { RefObject } from "react";
import type { PoseAnalysis } from "../services/poseService";

interface Props {
  videoRef: RefObject<HTMLVideoElement | null>;
  analysis: PoseAnalysis;
}

const CONNECTIONS = [
  ["shoulder", "hip"],
  ["hip", "knee"],
  ["knee", "ankle"],
  ["ankle", "heel"],
  ["heel", "foot_index"]
];

export default function PoseOverlay({
  videoRef,
  analysis
}: Props) {

  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {

    let animationId = 0;

    function draw() {

      const video = videoRef.current;
      const canvas = canvasRef.current;

      if (video && canvas && video.videoWidth) {

        if (
          canvas.width !== video.videoWidth ||
          canvas.height !== video.videoHeight
        ) {
          canvas.width = video.videoWidth;
          canvas.height = video.videoHeight;
        }

        const ctx = canvas.getContext("2d");

        if (ctx) {

          ctx.clearRect(
            0, 0, canvas.width, canvas.height
          );

          const sampleIndex = Math.min(
            analysis.frames.length - 1,
            Math.round(
              video.currentTime * analysis.sample_rate
            )
          );

          const frame = analysis.frames[sampleIndex];

          const points =
            frame &&
            Math.abs(
              frame.timestamp_s - video.currentTime
            ) <= 1 / analysis.sample_rate
              ? frame.landmarks
              : null;

          if (points) {

            for (const side of ["left", "right"]) {

              const color =
                side === "left" ? "#00e5ff" : "#ffcc00";

              ctx.strokeStyle = color;
              ctx.fillStyle = color;
              ctx.lineWidth = 2.5;

              for (const [start, end] of CONNECTIONS) {

                const a = points[`${side}_${start}`];
                const b = points[`${side}_${end}`];

                if (!a?.usable || !b?.usable) continue;

                ctx.beginPath();

                ctx.moveTo(
                  a.x * canvas.width,
                  a.y * canvas.height
                );

                ctx.lineTo(
                  b.x * canvas.width,
                  b.y * canvas.height
                );

                ctx.stroke();
              }

              for (const [name, p] of Object.entries(points)) {

                if (!name.startsWith(side) || !p.usable) {
                  continue;
                }

                ctx.beginPath();

                ctx.arc(
                  p.x * canvas.width,
                  p.y * canvas.height,
                  3,
                  0,
                  2 * Math.PI
                );

                ctx.fill();
              }
            }
          }
        }
      }

      animationId = requestAnimationFrame(draw);
    }

    draw();

    return () => cancelAnimationFrame(animationId);

  }, [analysis, videoRef]);

  return (
    <canvas
      ref={canvasRef}
      aria-label="Estimated pose landmarks"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none"
      }}
    />
  );
}
