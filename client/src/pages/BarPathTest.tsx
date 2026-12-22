import { useEffect, useRef, useState } from "react";

const API = "http://127.0.0.1:8000/api/videos";

type Point = {
  frame_index: number;
  timestamp_s: number;
  x: number | null;
  y: number | null;
  status: string;
  match_score: number | null;
};
type TrackResult = {
  fps: number;
  width: number;
  height: number;
  total_frames: number;
  tracked_frames: number;
  unavailable_frames: number;
  tracking_coverage: number;
  horizontal_span_px: number | null;
  uncertainty: string;
  points: Point[];
};

async function checked(response: Response) {
  if (!response.ok) {
    const body = await response.text();
    throw new Error(`HTTP ${response.status}: ${body}`);
  }
  return response;
}

export default function BarPathTest() {
  const [videoUrl, setVideoUrl] = useState("");
  const [seedUrl, setSeedUrl] = useState("");
  const [videoId, setVideoId] = useState("");
  const [seed, setSeed] = useState<{ x: number; y: number } | null>(null);
  const [result, setResult] = useState<TrackResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Choose a side-view squat video.");
  const [error, setError] = useState("");
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => () => { if (videoUrl) URL.revokeObjectURL(videoUrl); }, [videoUrl]);
  useEffect(() => () => { if (seedUrl) URL.revokeObjectURL(seedUrl); }, [seedUrl]);

  async function upload(file: File) {
    setBusy(true);
    setError("");
    setSeed(null);
    setResult(null);
    setVideoId("");
    setSeedUrl("");
    setVideoUrl(URL.createObjectURL(file));
    setStatus("Uploading video…");
    try {
      const form = new FormData();
      form.append("file", file);
      const uploaded = await (await checked(await fetch(`${API}/upload`, {
        method: "POST", body: form,
      }))).json();
      // Accept both the compact UUID from upload and the hyphenated representation.
      const id = String(uploaded.video_id).replace(
        /^([a-f0-9]{8})([a-f0-9]{4})([a-f0-9]{4})([a-f0-9]{4})([a-f0-9]{12})$/i,
        "$1-$2-$3-$4-$5"
      );
      setStatus("Loading first decoded frame…");
      const image = await (await checked(await fetch(`${API}/${id}/bar-seed-frame`))).blob();
      setVideoId(id);
      setSeedUrl(URL.createObjectURL(image));
      setStatus("Click the visible center of the barbell end or plate hub.");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("Upload or frame extraction failed.");
    } finally {
      setBusy(false);
    }
  }

  async function track() {
    if (!seed || !videoId) return;
    setBusy(true);
    setError("");
    setResult(null);
    setStatus("Tracking the manually selected hub in video frames…");
    try {
      const response = await checked(await fetch(`${API}/${videoId}/bar-path`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(seed),
      }));
      setResult(await response.json());
      setStatus("Tracking complete. Play the video and visually check the path.");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("Tracking failed.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const v = video.current;
    const c = canvas.current;
    if (!v || !c || !result) return;
    const ctx = c.getContext("2d");
    if (!ctx) return;
    let raf = 0;
    function draw() {
      if (!v || !c || !ctx || !result) return;
      if (v.videoWidth > 0 && v.videoHeight > 0) {
        if (c.width !== v.videoWidth || c.height !== v.videoHeight) {
          c.width = v.videoWidth;
          c.height = v.videoHeight;
        }
        ctx.clearRect(0, 0, c.width, c.height);
        const i = Math.min(result.points.length - 1, Math.max(0, Math.floor(v.currentTime * result.fps + 1e-6)));
        // Show the trajectory only through the current video time. Never bridge rejected frames.
        ctx.strokeStyle = "#22d3ee";
        ctx.lineWidth = Math.max(2, c.width / 150);
        ctx.beginPath();
        let connected = false;
        for (let j = 0; j <= i; j++) {
          const p = result.points[j];
          if (p.x === null || p.y === null) { connected = false; continue; }
          const x = p.x * (c.width - 1), y = p.y * (c.height - 1);
          if (connected) ctx.lineTo(x, y); else ctx.moveTo(x, y);
          connected = true;
        }
        ctx.stroke();
        const current = result.points[i];
        if (current?.x != null && current.y != null &&
            Math.abs(v.currentTime - current.timestamp_s) <= 1.5 / result.fps) {
          ctx.fillStyle = current.status === "manual_seed" ? "#facc15" : "#22d3ee";
          ctx.beginPath();
          ctx.arc(current.x * (c.width - 1), current.y * (c.height - 1), Math.max(4, c.width / 80), 0, 2 * Math.PI);
          ctx.fill();
        } else {
          ctx.fillStyle = "#fff";
          ctx.font = "bold 12px sans-serif";
          ctx.fillText("Bar tracking unavailable", 8, 18);
        }
      }
      raf = requestAnimationFrame(draw);
    }
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [result, videoUrl]);

  function download() {
    if (!result) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "bar_path.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <main style={{ maxWidth: 900, margin: "30px auto", padding: 16, fontFamily: "system-ui" }}>
      <h1>Barbell Path Test</h1>
      <p>Side-view MP4 or WebM. Maximum 60 seconds and 100 MB. Use a stationary camera and a visible plate hub.</p>
      <input type="file" accept=".mp4,.webm" disabled={busy} onChange={e => {
        const file = e.target.files?.[0];
        if (file) void upload(file);
      }} />
      <p role="status" aria-live="polite">{status}</p>
      {error && <p role="alert" style={{ color: "#b91c1c", overflowWrap: "anywhere" }}>{error}</p>}
      {seedUrl && (
        <section>
          <h2>1. Mark the visible hub</h2>
          <p>If the bar end isn't visible in the first frame, don't guess. Choose a better-framed clip.</p>
          <div style={{ position: "relative", display: "inline-block", maxWidth: "100%" }}>
            <img
              src={seedUrl}
              alt="First decoded video frame; click the center of the visible barbell hub"
              style={{ display: "block", maxWidth: "100%", maxHeight: 440, cursor: busy ? "wait" : "crosshair" }}
              onClick={e => {
                if (busy) return;
                const r = e.currentTarget.getBoundingClientRect();
                setSeed({ x: (e.clientX - r.left)/r.width, y: (e.clientY - r.top)/r.height });
                setResult(null);
                setStatus("Hub marked. Start tracking.");
              }}
            />
            {seed && <span style={{ position: "absolute", left: `${seed.x*100}%`, top: `${seed.y*100}%`, transform: "translate(-50%,-50%)", width: 14, height: 14, border: "2px solid #facc15", borderRadius: "50%", pointerEvents: "none" }} />}
          </div>
          <div><button disabled={!seed || busy} onClick={() => void track()}>{busy ? "Processing…" : "Track bar path"}</button></div>
        </section>
      )}
      {videoUrl && (
        <section>
          <h2>2. Review video</h2>
          <div style={{ position: "relative", display: "inline-block", maxWidth: "100%" }}>
            <video ref={video} src={videoUrl} controls playsInline style={{ display: "block", maxWidth: "100%", maxHeight: 480 }} />
            {result && <canvas ref={canvas} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }} />}
          </div>
          {result && <>
            <p>Yellow: manual hub mark. Cyan: image-match candidates. Breaks: unavailable frames.</p>
            <ul>
              <li>Total decoded frames: {result.total_frames}</li>
              <li>Tracked frames: {result.tracked_frames}</li>
              <li>Manual seed frames: 1</li>
              <li>Unavailable frames: {result.unavailable_frames}</li>
              <li>Candidate coverage (excluding manual seed): {(result.tracking_coverage*100).toFixed(1)}%</li>
              <li>Observed horizontal span (not a pass/fail threshold): {result.horizontal_span_px ?? "Unavailable"} px</li>
            </ul>
            <p>{result.uncertainty}</p>
            <button onClick={download}>Download bar path JSON</button>
          </>}
        </section>
      )}
    </main>
  );
}
