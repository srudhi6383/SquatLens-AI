
import { useEffect, useRef, useState } from "react";
import { analyzeVideoPose } from "../services/poseService";
import type { PoseAnalysis } from "../services/poseService";
import PoseOverlay from "../components/PoseOverlay";

export default function PoseAnalysisTest() {

  const videoRef = useRef<HTMLVideoElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [videoUrl, setVideoUrl] = useState("");
  const [analysis, setAnalysis] =
    useState<PoseAnalysis | null>(null);

  const [progress, setProgress] = useState(0);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {

    return () => {
      if (videoUrl) {
        URL.revokeObjectURL(videoUrl);
      }
    };

  }, [videoUrl]);

  async function handleAnalyze() {

    if (!file) return;

    setProcessing(true);
    setProgress(0);
    setError("");
    setAnalysis(null);

    try {

      const result = await analyzeVideoPose(
        file,
        setProgress
      );

      setAnalysis(result);

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Pose analysis failed."
      );

    } finally {

      setProcessing(false);
    }
  }

  function downloadJSON() {

    if (!analysis) return;

    const blob = new Blob(
      [JSON.stringify(analysis, null, 2)],
      { type: "application/json" }
    );

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");
    link.href = url;
    link.download = "pose_analysis.json";

    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (

    <main style={{ padding: 24 }}>

      <h1>SquatLens AI</h1>
      <p>
        Upload a side-view squat video to test pose tracking.
      </p>

      <input
        type="file"
        accept=".mp4,.webm"
        disabled={processing}
        onChange={event => {

          const selected = event.target.files?.[0];

          if (!selected) return;

          setFile(selected);
          setAnalysis(null);
          setProgress(0);
          setError("");

          setVideoUrl(
            URL.createObjectURL(selected)
          );
        }}
      />

      <button
        disabled={!file || processing}
        onClick={handleAnalyze}
      >
        {processing ? "Processing..." : "Analyze Video"}
      </button>

      {processing && (
        <div>
          <p>
            {progress === 0
              ? "Initializing pose analysis..."
              : `Processing: ${progress}%`}
          </p>

          <progress
            value={progress}
            max={100}
          />
        </div>
      )}

      {error && (
        <p style={{ color: "red" }}>
          {error}
        </p>
      )}

      {videoUrl && (
        <div
          style={{
            position: "relative",
            width: "100%",
            maxWidth: 400,
            marginTop: 20
          }}
        >
          <video
            ref={videoRef}
            src={videoUrl}
            controls
            style={{
              display: "block",
              width: "100%",
              height: "auto"
            }}
          />

          {analysis && (
            <PoseOverlay
              videoRef={videoRef}
              analysis={analysis}
            />
          )}
        </div>
      )}

      {analysis && (
        <section>

          <h2>Pose Analysis Results</h2>
          <p>Landmarks are model estimates.</p>

          <ul>
            <li>
              Total samples: {analysis.total_samples}
            </li>

            <li>
              Single pose: {analysis.single_pose_samples}
            </li>

            <li>
              No pose: {analysis.no_pose_samples}
            </li>

            <li>
              Multiple poses: {analysis.multiple_pose_samples}
            </li>
          </ul>

          <button onClick={downloadJSON}>
            Download Pose JSON
          </button>

        </section>
      )}

    </main>
  );
}
