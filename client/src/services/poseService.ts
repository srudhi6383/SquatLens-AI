import { FilesetResolver, PoseLandmarker } from "@mediapipe/tasks-vision";

const SAMPLE_RATE = 15;
const MIN_VISIBILITY = 0.5;

export const LANDMARKS = {
  left_shoulder: 11,
  right_shoulder: 12,
  left_hip: 23,
  right_hip: 24,
  left_knee: 25,
  right_knee: 26,
  left_ankle: 27,
  right_ankle: 28,
  left_heel: 29,
  right_heel: 30,
  left_foot_index: 31,
  right_foot_index: 32
};

export interface PosePoint {
  x: number;
  y: number;
  visibility: number | null;
  usable: boolean;
  observation_type: "pose_estimated";
}

export interface PoseFrame {
  sample_index: number;
  timestamp_s: number;
  status: "single_pose" | "no_pose" | "multiple_poses";
  landmarks: Record<string, PosePoint> | null;
}

export interface PoseAnalysis {
  model: string;
  duration: number;
  width: number;
  height: number;
  sample_rate: number;
  timestamp_source: string;
  total_samples: number;
  single_pose_samples: number;
  no_pose_samples: number;
  multiple_pose_samples: number;
  frames: PoseFrame[];
}

function waitForVideoEvent(
  video: HTMLVideoElement,
  event: string,
  action: () => void
): Promise<void> {

  return new Promise((resolve, reject) => {

    const cleanup = () => {
      clearTimeout(timer);
      video.removeEventListener(event, onSuccess);
      video.removeEventListener("error", onError);
    };

    const onSuccess = () => {
      cleanup();
      resolve();
    };

    const onError = () => {
      cleanup();
      reject(new Error("Unable to decode video."));
    };

    const timer = setTimeout(() => {
      cleanup();
      reject(new Error(`Video ${event} timed out.`));
    }, 15000);

    video.addEventListener(event, onSuccess);
    video.addEventListener("error", onError);

    action();
  });
}

export async function analyzeVideoPose(
  file: File,
  onProgress: (progress: number) => void
): Promise<PoseAnalysis> {

  if (file.size > 100_000_000) {
    throw new Error("Video exceeds 100 MB.");
  }

  if (!/\.(mp4|webm)$/i.test(file.name)) {
    throw new Error("Only MP4 and WebM are supported.");
  }

  const video = document.createElement("video");

  video.preload = "auto";
  video.muted = true;
  video.playsInline = true;

  const url = URL.createObjectURL(file);

  let detector: PoseLandmarker | null = null;

  try {

    await waitForVideoEvent(
      video,
      "loadeddata",
      () => {
        video.src = url;
      }
    );

    const duration = video.duration;
    const width = video.videoWidth;
    const height = video.videoHeight;

    if (
      !Number.isFinite(duration) ||
      duration <= 0 ||
      duration > 60 ||
      !width ||
      !height
    ) {
      throw new Error(
        "Invalid video or duration exceeds 60 seconds."
      );
    }

    const vision =
      await FilesetResolver.forVisionTasks("/wasm");

    detector = await PoseLandmarker.createFromOptions(
      vision,
      {
        baseOptions: {
          modelAssetPath:
            "/models/pose_landmarker_lite.task",
          delegate: "CPU"
        },

        runningMode: "VIDEO",
        numPoses: 2,
        minPoseDetectionConfidence: 0.5,
        minPosePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5
      }
    );

    const frames: PoseFrame[] = [];

    const totalSamples = Math.ceil(
      duration * SAMPLE_RATE
    );

    for (let i = 0; i < totalSamples; i++) {

      const timestamp = i / SAMPLE_RATE;

      if (Math.abs(video.currentTime - timestamp) > 0.001) {

        await waitForVideoEvent(
          video,
          "seeked",
          () => {
            video.currentTime = timestamp;
          }
        );
      }

      if (video.readyState < 2) {
        throw new Error("Video frame is unavailable.");
      }

      const result = detector.detectForVideo(
        video,
        Math.round(timestamp * 1000)
      );

      let status: PoseFrame["status"] = "no_pose";
      let landmarks: PoseFrame["landmarks"] = null;

      if (result.landmarks.length === 1) {

        status = "single_pose";
        landmarks = {};

        const pose = result.landmarks[0];

        for (const [name, index] of Object.entries(LANDMARKS)) {

          const point = pose[index];

          if (
            !Number.isFinite(point.x) ||
            !Number.isFinite(point.y)
          ) continue;

          const visibility = Number.isFinite(point.visibility)
            ? point.visibility
            : null;

          landmarks[name] = {
            x: point.x,
            y: point.y,
            visibility,

            usable:
              visibility !== null &&
              visibility >= MIN_VISIBILITY &&
              point.x >= 0 && point.x < 1 &&
              point.y >= 0 && point.y < 1,

            observation_type: "pose_estimated"
          };
        }

      } else if (result.landmarks.length > 1) {

        status = "multiple_poses";
      }

      frames.push({
        sample_index: i,
        timestamp_s: timestamp,
        status,
        landmarks
      });

      onProgress(
        Math.round(((i + 1) / totalSamples) * 100)
      );

      // Give the browser time to update the UI.
      if (i % 5 === 0) {
        await new Promise(resolve => setTimeout(resolve, 0));
      }
    }

    return {
      model: "MediaPipe Pose Landmarker Lite",
      duration,
      width,
      height,
      sample_rate: SAMPLE_RATE,
      timestamp_source: "requested_browser_seek_time",

      total_samples: frames.length,

      single_pose_samples: frames.filter(
        f => f.status === "single_pose"
      ).length,

      no_pose_samples: frames.filter(
        f => f.status === "no_pose"
      ).length,

      multiple_pose_samples: frames.filter(
        f => f.status === "multiple_poses"
      ).length,

      frames
    };

  } finally {

    detector?.close();
    video.pause();
    video.removeAttribute("src");
    video.load();
    URL.revokeObjectURL(url);
  }
}
