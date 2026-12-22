import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, MouseEvent, RefObject } from "react";
import { analyzeVideoPose } from "../services/poseService";
import type { PoseAnalysis, PosePoint } from "../services/poseService";
import "./SquatLens.css";

const API = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "") + "/api/videos";
type Seed = { x: number; y: number };
type Verdict = "meets_standard" | "does_not_meet_standard" | "cannot_assess";
type ReviewRule = "SQ01" | "SQ02" | "SQ05";
type Review = { rep_id: number; rule_id: ReviewRule; frame_index: number; [key: string]: unknown };
type Rep = {
  rep_id: number; start_timestamp_s: number; bottom_timestamp_s: number; end_timestamp_s: number;
  duration_s: number; bottom_knee_angle_deg: number | null; bottom_hip_angle_proxy_deg: number | null;
  bottom_torso_to_image_horizontal_deg: number | null; bottom_hip_knee_center_delta_px: number | null;
  valid_sample_count: number; total_sample_count: number; missing_or_unusable_samples: number[];
  angle_jump_samples: number[]; review_required: boolean;
};
type BarPoint = { frame_index: number; timestamp_s: number; x: number | null; y: number | null; status: string };
type BarPath = { fps: number; total_frames: number; tracked_frames: number; unavailable_frames: number;
  tracking_coverage: number; points: BarPoint[]; uncertainty: string };
type Evidence = { measurement_key: string; value: unknown; unit: string | null; timestamp_s: number | null;
  frame_index: number | null; sample_index: number | null; observation_type: string; uncertainty: string; provenance: string };
type Finding = { rep_id: number | null; rule_id: string; rule_name: string; result: Verdict; standard: string;
  source: { reference_pages: number[]; combined_pdf_pages: number[]; sections: string[] };
  evidence: Evidence[]; explanation: string; feedback: string; uncertainty: string; review_provenance: string;
  missing_evidence_gates: string[] };
type Report = { skill_version: string; method: string; summary: {
  rep_candidate_count: number; finding_count: number; meets_standard: number; does_not_meet_standard: number;
  cannot_assess: number; manual_review_count: number; note: string };
  video_metadata: { width: number; height: number; fps: number; total_frames: number; duration_s: number };
  movement: { repetitions: Rep[]; selected_side: "left" | "right" | null; incomplete_candidates: unknown[] };
  bar_path: BarPath | null; bar_tracking_error: string | null; findings: Finding[] };
type Stage = "idle" | "uploading" | "marking" | "pose" | "assessing" | "ready" | "reviewing";
const titles: Record<Verdict, string> = {
  meets_standard: "Meets standard", does_not_meet_standard: "Does not meet standard", cannot_assess: "Cannot assess"
};
const friendly = (value: string) => value.replace(/_/g, " ");
const time = (value: number) => value.toFixed(2) + "s";
const metric = (value: number | null, suffix: string) => value == null ? "Unavailable" : Number(value.toFixed(1)) + suffix;
function valueText(value: unknown, unit: string | null) {
  if (value === null || value === undefined) return "Unavailable";
  if (typeof value === "object" && value && "lower" in value && "upper" in value) {
    return `[${String(value.lower)}, ${String(value.upper)}]${unit ? " " + unit : ""}`;
  }
  if (typeof value === "number" && unit === "ratio") return (100 * value).toFixed(1) + "%";
  return (typeof value === "string" ? friendly(value) : String(value)) + (unit ? " " + unit : "");
}
const errorText = (error: unknown) => error instanceof Error ? error.message : String(error);

async function checked(response: Response) {
  if (!response.ok) {
    let message = `Request failed (HTTP ${response.status})`;
    try { const body = await response.json(); if (body.detail) message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail); } catch { /* retain status */ }
    throw new Error(message);
  }
  return response;
}
function uploadVideo(file: File, progress: (n: number) => void): Promise<{ video_id: string }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", API + "/upload");
    xhr.timeout = 120000;
    xhr.upload.onprogress = e => { if (e.lengthComputable) progress(Math.round(e.loaded/e.total*100)); };
    xhr.onerror = () => reject(new Error("Upload failed. Check that the backend is running."));
    xhr.ontimeout = () => reject(new Error("Upload timed out."));
    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText);
        if (xhr.status < 200 || xhr.status >= 300) throw new Error(typeof data.detail === "string" ? data.detail : `Upload failed (HTTP ${xhr.status}).`);
        if (!data.video_id) throw new Error("Upload returned no video ID.");
        resolve(data);
      } catch (e) { reject(e); }
    };
    const form = new FormData(); form.append("file", file); xhr.send(form);
  });
}
async function runAssessment(videoId: string, pose: PoseAnalysis, seed: Seed | null, reviews: Review[]): Promise<Report> {
  const response = await checked(await fetch(`${API}/${videoId}/assessment`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pose_analysis: pose, bar_seed: seed, reviews })
  }));
  return response.json();
}
function downloadReport(report: Report) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
  const link = document.createElement("a"); link.href = url; link.download = "squatlens-assessment.json"; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function VideoOverlay({ videoRef, pose, report, showPose, showBar }: {
  videoRef: RefObject<HTMLVideoElement | null>; pose: PoseAnalysis; report: Report; showPose: boolean; showBar: boolean;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const video = videoRef.current, canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!video || !canvas || !ctx) return;
    let animation = 0;
    function draw() {
      if (!video || !canvas || !ctx) return;
      if (video.videoWidth && video.videoHeight) {
        if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
          canvas.width = video.videoWidth; canvas.height = video.videoHeight;
        }
        const w = canvas.width, h = canvas.height, t = video.currentTime;
        ctx.clearRect(0, 0, w, h);
        const radius = Math.max(2.8, w / 100);
        ctx.lineWidth = Math.max(1.7, w / 160); ctx.lineJoin = "round"; ctx.lineCap = "round";
        const sample = pose.frames[Math.min(pose.frames.length-1, Math.max(0, Math.round(t * pose.sample_rate)))];
        const side = report.movement.selected_side;
        if (showPose && side && sample?.status === "single_pose" && sample.landmarks &&
            Math.abs(t - sample.timestamp_s) <= 0.75 / pose.sample_rate) {
          const get = (joint: string): PosePoint | undefined => {
            const p = sample.landmarks?.[`${side}_${joint}`];
            return p?.usable && Number.isFinite(p.x) && Number.isFinite(p.y) ? p : undefined;
          };
          ctx.strokeStyle = "#ffbd61"; ctx.fillStyle = "#ffbd61";
          const segments = [["shoulder","hip"], ["hip","knee"], ["knee","ankle"], ["ankle","heel"], ["heel","foot_index"]];
          for (const [a,b] of segments) {
            const p = get(a), q = get(b);
            if (!p || !q) continue;
            ctx.beginPath(); ctx.moveTo(p.x*w,p.y*h); ctx.lineTo(q.x*w,q.y*h); ctx.stroke();
          }
          for (const name of ["shoulder","hip","knee","ankle","heel","foot_index"]) {
            const p = get(name); if (!p) continue;
            ctx.beginPath(); ctx.arc(p.x*w,p.y*h,radius,0,Math.PI*2); ctx.fill();
          }
        }
        if (showBar && report.bar_path) {
          const bar = report.bar_path, points = bar.points;
          const idx = Math.min(points.length-1, Math.max(0, Math.floor(t*bar.fps+1e-6)));
          const rep = report.movement.repetitions.find(r => r.start_timestamp_s <= t && t <= r.end_timestamp_s);
          const start = rep ? Math.max(0, Math.ceil(rep.start_timestamp_s*bar.fps-1e-3)) : 0;
          ctx.strokeStyle = "#39d9bf"; ctx.lineWidth = Math.max(1.8,w/140);
          ctx.beginPath(); let connected = false;
          for (let j=start; j<=idx; j++) {
            const p = points[j]; if (!p || p.x===null || p.y===null) { connected=false; continue; }
            const x=p.x*(w-1), y=p.y*(h-1);
            if (connected) ctx.lineTo(x,y); else ctx.moveTo(x,y);
            connected=true;
          }
          ctx.stroke();
          const p = points[idx];
          if (p && p.x!==null && p.y!==null && Math.abs(t-p.timestamp_s)<=1.5/bar.fps) {
            ctx.fillStyle = p.status === "manual_seed" ? "#f9fafb" : "#39d9bf";
            ctx.beginPath(); ctx.arc(p.x*(w-1),p.y*(h-1),radius*1.4,0,Math.PI*2); ctx.fill();
          }
        }
      }
      animation = requestAnimationFrame(draw);
    }
    animation=requestAnimationFrame(draw);
    return () => cancelAnimationFrame(animation);
  }, [videoRef, pose, report, showPose, showBar]);
  return <canvas ref={canvasRef} className="sl-overlay" aria-hidden="true" />;
}

const reviewTitles: Record<ReviewRule,string> = { SQ01:"Depth landmarks", SQ02:"Bar path", SQ05:"Visible foot contact" };
const gateLabels: Record<string,string> = {
  side_view_confirmed:"This is a clear side view.",
  level_floor_confirmed:"The image is level (floor is horizontal in the image).",
  bottom_confirmed:"This exact frame is the bottom of this rep.",
  landmarks_confirmed:"I can distinguish the hip crease and top of the kneecap.",
  bands_confirmed:"My marked bands include the plausible vertical locations of both landmarks.",
  whole_rep_reviewed:"I reviewed the whole candidate rep during playback.",
  stable_camera_confirmed:"The camera stays fixed throughout this rep.",
  hub_path_confirmed:"The overlay follows the same visible bar hub throughout this rep.",
  visual_observation_confirmed:"I can clearly verify my selected observation from the video.",
  heel_forefoot_visible:"The visible foot's heel and forefoot can be seen throughout.",
  ground_contact_visible:"The visible sole-to-floor contact is clear throughout."
};
const gateNames: Record<ReviewRule,string[]> = {
  SQ01:["side_view_confirmed","level_floor_confirmed","bottom_confirmed","landmarks_confirmed","bands_confirmed"],
  SQ02:["side_view_confirmed","level_floor_confirmed","whole_rep_reviewed","stable_camera_confirmed","hub_path_confirmed","visual_observation_confirmed"],
  SQ05:["side_view_confirmed","whole_rep_reviewed","heel_forefoot_visible","ground_contact_visible","visual_observation_confirmed"]
};
const observations = {
  SQ02:[["vertical_within_verified_video_resolution","Appears vertical within the available resolution"],["clear_nonvertical_excursion","Clearly visible nonvertical excursion"]],
  SQ05:[["visible_foot_remains_flat","Visible foot remains flat"],["clear_heel_or_forefoot_lift","Clear heel or forefoot lift"]]
};

function ReviewPanel({ report, rep, rule, videoId, disabled, onSave, onClose, onSeek }: {
 report: Report; rep: Rep; rule: ReviewRule; videoId: string; disabled: boolean;
 onSave:(review:Review)=>void; onClose:()=>void; onSeek:(t:number)=>void;
}) {
  const {fps,height,total_frames}=report.video_metadata;
  const min=Math.max(0,Math.ceil(rep.start_timestamp_s*fps-0.003));
  const max=Math.min(total_frames-1,Math.floor(rep.end_timestamp_s*fps+0.003));
  const initial=Math.max(min,Math.min(max,Math.round(rep.bottom_timestamp_s*fps)));
  const [chosen,setChosen]=useState(initial);
  const [loaded,setLoaded]=useState<number | null>(null);
  const [image,setImage]=useState("");
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  const [marks,setMarks]=useState<{x:number;y:number}[]>([]);
  const [gates,setGates]=useState<Record<string,boolean>>({});
  const [observation,setObservation]=useState("");
  const request=useRef<AbortController | null>(null);
  async function loadFrame(index:number) {
    request.current?.abort();
    const controller=new AbortController(); request.current=controller;
    setLoading(true);setError("");setMarks([]);setGates({});setLoaded(null);setImage("");
    try {
      const res=await checked(await fetch(`${API}/${videoId}/review-frame/${index}`,{signal:controller.signal}));
      const blob=await res.blob(); if(controller.signal.aborted) return;
      setImage(URL.createObjectURL(blob));setLoaded(index);
    } catch(e) {if(!controller.signal.aborted) setError(errorText(e));}
    finally {if(!controller.signal.aborted) setLoading(false);}
  }
  useEffect(()=>{ void loadFrame(initial); return ()=>request.current?.abort(); }, [videoId,initial]);
  useEffect(()=>()=>{if(image) URL.revokeObjectURL(image);},[image]);
  function mark(event:MouseEvent<HTMLImageElement>){
    if(rule!=="SQ01" || marks.length>=4 || disabled || loading) return;
    const rect=event.currentTarget.getBoundingClientRect();
    setMarks(old=>[...old,{x:100*(event.clientX-rect.left)/rect.width,y:Math.max(0,Math.min(height-1,Math.round((event.clientY-rect.top)/rect.height*(height-1))))}]);
  }
  const band=(a:number,b:number)=>[Math.min(marks[a].y,marks[b].y),Math.max(marks[a].y,marks[b].y)];
  const bandsValid=marks.length===4 && marks[0].y!==marks[1].y && marks[2].y!==marks[3].y;
  const canSave=!disabled&&!loading&&loaded===chosen&&gateNames[rule].every(g=>gates[g])&&(rule==="SQ01"?bandsValid:!!observation);
  function save(){
    if(!canSave||loaded===null)return;
    const data:Review={rep_id:rep.rep_id,rule_id:rule,frame_index:loaded,...gates};
    if(rule==="SQ01") {
      data.hip_crease_y_range_px=band(0,1); data.patella_top_y_range_px=band(2,3);
    } else data.observation=observation;
    onSave(data);
  }
  return <section className="sl-card sl-review" id="sl-review">
    <div className="sl-row sl-between"><div><h2>Review rep {rep.rep_id} · {reviewTitles[rule]}</h2><p>Optional human review. Leave the result unknown whenever evidence is unclear.</p></div><button className="sl-btn-ghost" onClick={onClose} disabled={disabled}>Close</button></div>
    <div className="sl-review-grid">
      <div>
        <label className="sl-label">Decoded frame <span>{chosen} · {time(chosen/fps)}</span>
          <input type="range" min={min} max={max} step={1} value={chosen} disabled={disabled||loading} onChange={e=>{setChosen(Number(e.target.value));setMarks([]);setGates({});}}/>
        </label>
        <div className="sl-row"><button className="sl-btn-secondary" disabled={disabled||loading||chosen===loaded} onClick={()=>void loadFrame(chosen)}>Load frame</button><button className="sl-btn-ghost" onClick={()=>onSeek(rep.start_timestamp_s)}>Watch rep</button></div>
        {loading&&<p role="status">Decoding review frame…</p>}{error&&<p className="sl-error" role="alert">{error}</p>}
        {image&&<div className="sl-mark-image">
          <img src={image} alt={`Decoded review frame ${loaded}`} onClick={mark} className={rule==="SQ01"?"sl-crosshair":""}/>
          {marks.map((p,i)=><span key={i} className={"sl-depth-mark "+(i<2?"hip":"knee")} style={{left:p.x+"%",top:p.y/(height-1)*100+"%"}}>{i<2?"H":"K"}{i%2+1}</span>)}
          {[0,2].map(i=>marks.length>=i+2&&<span key={i} className={"sl-band "+(i===0?"hip":"knee")} style={{top:band(i,i+1)[0]/(height-1)*100+"%",height:(band(i,i+1)[1]-band(i,i+1)[0])/(height-1)*100+"%"}}/>)}
        </div>}
        {rule==="SQ01"&&<div><p className="sl-small">{["Mark the upper edge of the hip-crease band.","Mark the lower edge of the hip-crease band.","Mark the upper edge of the kneecap-top band.","Mark the lower edge of the kneecap-top band.","Review both marked bands."][marks.length]}</p><button className="sl-btn-ghost" onClick={()=>{setMarks([]);setGates({});}} disabled={disabled||!marks.length}>Reset marks</button></div>}
      </div>
      <div>
        {rule==="SQ01"?<p>Click four points to mark plausible vertical bands, not guessed exact joint centers. The engine compares the entire range to the source's depth rule.</p>:<label className="sl-label">What did you observe?<select value={observation} onChange={e=>setObservation(e.target.value)} disabled={disabled}><option value="">Choose only if clear</option>{observations[rule].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>}
        <fieldset className="sl-fieldset"><legend>Confirm evidence</legend>{gateNames[rule].map(g=><label className="sl-check" key={g}><input type="checkbox" checked={!!gates[g]} onChange={e=>setGates(old=>({...old,[g]:e.target.checked}))} disabled={disabled}/>{gateLabels[g]}</label>)}</fieldset>
        <button className="sl-btn" disabled={!canSave} onClick={save}>{disabled?"Reassessing…":"Save review and reassess"}</button>
        <p className="sl-small">Result provenance is manual review, not automatic AI verification.</p>
      </div>
    </div>
  </section>;
}

function FindingCard({finding,onSeek,onReview,onRemove,busy}:{finding:Finding;onSeek:(t:number)=>void;onReview:(r:ReviewRule)=>void;onRemove:()=>void;busy:boolean}) {
  const canReview=finding.rep_id!==null && ["SQ01","SQ02","SQ05"].includes(finding.rule_id);
  return <article className="sl-finding">
    <div className="sl-row sl-between sl-finding-top"><h3>{finding.rule_name}</h3><span className={"sl-badge "+finding.result}>{titles[finding.result]}</span></div>
    <p className="sl-rule">{finding.standard}</p><p className="sl-source">{finding.rule_id} · Reference pp. {finding.source.reference_pages.join(", ")}</p>
    {finding.evidence.length>0&&<div className="sl-evidence">{finding.evidence.map((e,i)=><div key={i} className="sl-evidence-row"><div><span>{friendly(e.measurement_key)}</span><strong>{valueText(e.value,e.unit)}</strong><small>{friendly(e.provenance)} · {friendly(e.observation_type)}</small></div>{e.timestamp_s!==null&&<button className="sl-time" onClick={()=>onSeek(e.timestamp_s!)} title={e.uncertainty}>{time(e.timestamp_s)} ↗</button>}</div>)}</div>}
    <p><strong>Finding:</strong> {finding.explanation}</p>
    <p><strong>Next step:</strong> {finding.feedback}</p>
    <details><summary>Reference and limitations</summary><p>Reference pages {finding.source.reference_pages.join(", ")} · PDF pages {finding.source.combined_pdf_pages.join(", ")}</p><p>{finding.source.sections.join(" · ")}</p><p>{finding.uncertainty}</p>{finding.evidence.map((e,i)=><p key={i} className="sl-small">{friendly(e.measurement_key)}: {e.uncertainty}</p>)}</details>
    {canReview&&<div className="sl-row"><button className="sl-btn-secondary" disabled={busy} onClick={()=>onReview(finding.rule_id as ReviewRule)}>{finding.review_provenance==="manual_review"?"Edit human review":"Review evidence"}</button>{finding.review_provenance==="manual_review"&&<button className="sl-btn-ghost" disabled={busy} onClick={onRemove}>Remove review</button>}</div>}
  </article>;
}

export default function SquatLens(){
  const [stage,setStage]=useState<Stage>("idle");
  const [file,setFile]=useState<File|null>(null);
  const [url,setUrl]=useState("");
  const [seedImage,setSeedImage]=useState("");
  const [videoId,setVideoId]=useState("");
  const [seed,setSeed]=useState<Seed|null>(null);
  const [pose,setPose]=useState<PoseAnalysis|null>(null);
  const [report,setReport]=useState<Report|null>(null);
  const [reviews,setReviews]=useState<Review[]>([]);
  const [error,setError]=useState("");
  const [progress,setProgress]=useState(0);
  const [repId,setRepId]=useState<number|null>(null);
  const [filter,setFilter]=useState<"all"|Verdict>("all");
  const [reviewRule,setReviewRule]=useState<ReviewRule|null>(null);
  const [showPose,setShowPose]=useState(true);const [showBar,setShowBar]=useState(true);
  const videoRef=useRef<HTMLVideoElement>(null);
  const inputRef=useRef<HTMLInputElement>(null);
  const busy=["uploading","pose","assessing","reviewing"].includes(stage);
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
  useEffect(()=>()=>{if(seedImage)URL.revokeObjectURL(seedImage);},[seedImage]);
  const activeRep=report?.movement.repetitions.find(r=>r.rep_id===repId);
  const findings=report?.findings.filter(f=>f.rep_id===repId&&(filter==="all"||f.result===filter))||[];
  async function choose(selected:File){
    if(busy)return;
    if(!/\.(mp4|webm)$/i.test(selected.name)||!selected.size||selected.size>100_000_000){setError("Choose a non-empty MP4 or WebM up to 100 MB.");return;}
    setError("");setFile(selected);setUrl(URL.createObjectURL(selected));setSeedImage("");setSeed(null);setPose(null);setReport(null);setReviews([]);setVideoId("");setReviewRule(null);setRepId(null);setFilter("all");
    setProgress(0);setStage("uploading");
    try{
      const upload=await uploadVideo(selected,setProgress);
      const id=upload.video_id.replace(/^([a-f0-9]{8})([a-f0-9]{4})([a-f0-9]{4})([a-f0-9]{4})([a-f0-9]{12})$/i,"$1-$2-$3-$4-$5");
      setVideoId(id);
      try {const image=await checked(await fetch(`${API}/${id}/bar-seed-frame`));setSeedImage(URL.createObjectURL(await image.blob()));}
      catch(e){setError("First-frame preview failed. You can still analyze pose without bar tracking. "+errorText(e));}
      setStage("marking");
    }catch(e){setError(errorText(e));setStage("idle");}
  }
  async function analyze(useSeed:Seed|null){
    if(!file||!videoId||busy)return;
    setError("");setSeed(useSeed);setStage("pose");setProgress(0);
    try{
      const p=await analyzeVideoPose(file,setProgress);setPose(p);setStage("assessing");
      const result=await runAssessment(videoId,p,useSeed,[]);setReport(result);setReviews([]);
      setRepId(result.movement.repetitions[0]?.rep_id??null);setShowPose(result.movement.repetitions.length>0);setShowBar(result.movement.repetitions.length>0 && !!result.bar_path);setFilter("all");setReviewRule(null);setStage("ready");
    }catch(e){setError(errorText(e));setStage("marking");}
  }
  async function reassess(next:Review[]){
    if(!pose||!report||busy)return;
    setError("");setStage("reviewing");
    try{const result=await runAssessment(videoId,pose,seed,next);setReport(result);setReviews(next);setReviewRule(null);}
    catch(e){setError(errorText(e));}
    finally{setStage("ready");}
  }
  function seek(t:number){
    if(videoRef.current&&Number.isFinite(t)){
      videoRef.current.pause();
      videoRef.current.currentTime=Math.max(0,Math.min(t,videoRef.current.duration||t));
      videoRef.current.scrollIntoView({behavior:"smooth",block:"nearest"});
    }
  }
  function selectRep(id:number|null){setRepId(id);setReviewRule(null);setFilter("all");}
  function openReview(rule:ReviewRule){setReviewRule(rule);setTimeout(()=>document.getElementById("sl-review")?.scrollIntoView({behavior:"smooth"}),50);}
  const status:Record<Stage,string>={idle:"Choose a video to begin.",uploading:"Uploading video…",marking:"Mark the bar hub or skip bar tracking.",pose:"Estimating body landmarks…",assessing:"Tracking bar and evaluating document rules…",ready:"Analysis complete.",reviewing:"Re-evaluating with human review…"};
  return <div className="sl">
    <header className="sl-header"><div className="sl-brand"><span className="sl-logo" aria-hidden="true">S</span><span>SquatLens <strong>AI</strong></span></div><span className="sl-header-meta">Side-view squat analysis</span></header>
    <main className="sl-main">
      <section className="sl-intro"><div><h1>Review your squat, frame by frame.</h1><p>See the movement, bar path and evidence behind each reference-based finding.</p></div>{report&&<div className="sl-row"><button className="sl-btn-ghost" onClick={()=>void reassess(reviews)} disabled={busy}>Reassess rules</button><button className="sl-btn-secondary" onClick={()=>downloadReport(report)} disabled={busy}>Download report ↓</button></div>}</section>
      <section className="sl-card sl-upload" onDragOver={e=>{e.preventDefault();}} onDrop={e=>{e.preventDefault();if(e.dataTransfer.files[0])void choose(e.dataTransfer.files[0]);}}>
        <div className="sl-upload-icon" aria-hidden="true">↑</div><div className="sl-upload-text"><h2>{file?.name||"Upload a side-view video"}</h2><p>MP4 or WebM · up to 60 seconds · 100 MB</p><p className="sl-small">Use a steady side camera, one lifter, entire body and visible bar end. Avoid cuts or zoom.</p></div>
        <input ref={inputRef} type="file" accept=".mp4,.webm,video/mp4,video/webm" hidden disabled={busy} onChange={(e:ChangeEvent<HTMLInputElement>)=>{const chosen=e.target.files?.[0];e.target.value="";if(chosen)void choose(chosen);}}/>
        <button className="sl-btn" disabled={busy} onClick={()=>inputRef.current?.click()}>{file?"Choose another video":"Choose video"}</button>
      </section>
      <div className="sl-status" role="status" aria-live="polite"><span className={busy?"sl-dot sl-pulse":"sl-dot"}/>{status[stage]}{(stage==="uploading"||stage==="pose")&&<><progress value={progress} max={100}/><span>{progress}%</span></>}</div>
      {error&&<div className="sl-error" role="alert">{error}</div>}
      {(stage==="marking"||stage==="pose"||stage==="assessing")&&<section className="sl-card sl-setup"><div><h2>Identify the barbell</h2><p>Click the center of the visible plate hub in the first frame. This manual mark initializes automatic image tracking.</p>{seedImage&&<div className="sl-mark-image sl-seed"><img src={seedImage} alt="First decoded frame; select the visible barbell hub" className="sl-crosshair" onClick={e=>{if(busy)return;const r=e.currentTarget.getBoundingClientRect();setSeed({x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height});}}/>{seed&&<span className="sl-seed-mark" style={{left:seed.x*100+"%",top:seed.y*100+"%"}}/>}</div>}</div><div className="sl-setup-controls"><p>Can't see the hub clearly? Skip bar tracking rather than guessing.</p><button className="sl-btn" disabled={busy||!seed} onClick={()=>void analyze(seed)}>Analyze video</button><button className="sl-btn-secondary" disabled={busy} onClick={()=>void analyze(null)}>Analyze without bar tracking</button>{seed&&<button className="sl-btn-ghost" disabled={busy} onClick={()=>setSeed(null)}>Clear mark</button>}</div></section>}
      {report&&pose&&<div className="sl-results">
        <section className="sl-summary" aria-label="Analysis summary">{[
          ["Rep candidates",report.summary.rep_candidate_count,"neutral"],["Meets standard",report.summary.meets_standard,"good"],["Does not meet",report.summary.does_not_meet_standard,"bad"],["Cannot assess",report.summary.cannot_assess,"uncertain"]
        ].map(([label,n,kind])=><div className={"sl-stat "+kind} key={String(label)}><span>{label}</span><strong>{n}</strong></div>)}</section>
        <p className="sl-summary-note">Unknown findings are not failures. {report.summary.manual_review_count} human reviews · skill v{report.skill_version}. No overall safety score.</p>
        {report.bar_tracking_error&&<div className="sl-error">Bar tracking unavailable: {report.bar_tracking_error}. Pose evidence is still included.</div>}
        {report.movement.repetitions.length===0&&<div className="sl-notice">No complete rep candidate was detected. Pose models can report false positives even without a visible lifter. Overlays are hidden by default. Use a full side-view clip from standing through the return to standing.</div>}
        <div className="sl-workspace">
          <section className="sl-card sl-video-card"><div className="sl-row sl-between"><h2>Movement replay</h2><span className="sl-small">{time(report.video_metadata.duration_s)}</span></div>
            <div className="sl-player"><div className="sl-video-wrap"><video ref={videoRef} src={url} controls playsInline preload="metadata" aria-label="Squat video"/><VideoOverlay videoRef={videoRef} pose={pose} report={report} showPose={showPose} showBar={showBar}/></div></div>
            <div className="sl-legend"><label><input type="checkbox" checked={showPose} onChange={e=>setShowPose(e.target.checked)}/><span className="sl-swatch amber"/>{report.movement.repetitions.length===0?"Pose estimates (debug only)":"Estimated pose"}</label><label><input type="checkbox" checked={showBar} onChange={e=>setShowBar(e.target.checked)}/><span className="sl-swatch teal"/>Bar image matches</label></div>
            <p className="sl-small">Amber = model-estimated joints, teal = candidate image tracking, white = manual seed. Missing points are not interpolated. Estimated joints may be inaccurate even when marked visible by the model.</p>
            <div className="sl-quality"><div><span>Samples reported as one pose</span><strong>{pose.single_pose_samples}/{pose.total_samples}</strong></div><div><span>Bar candidate coverage</span><strong>{report.bar_path?(100*report.bar_path.tracking_coverage).toFixed(1)+"%":"Unavailable"}</strong></div></div>
          </section>
          <section className="sl-card sl-reps"><h2>Repetition candidates</h2><p>Choose a rep to inspect its estimated bottom and findings.</p><div className="sl-rep-list">{report.movement.repetitions.map(rep=><button key={rep.rep_id} className={"sl-rep "+(repId===rep.rep_id?"selected":"")} onClick={()=>{selectRep(rep.rep_id);seek(rep.bottom_timestamp_s);}}><div><strong>Rep {rep.rep_id}</strong><span>{time(rep.start_timestamp_s)} – {time(rep.end_timestamp_s)}</span></div><span>Bottom {time(rep.bottom_timestamp_s)} ↗</span></button>)}<button className={"sl-rep "+(repId===null?"selected":"")} onClick={()=>selectRep(null)}><div><strong>Set-level findings</strong><span>Setup and equipment procedures</span></div><span>→</span></button></div>
          {activeRep&&<><h3>Estimated bottom · {time(activeRep.bottom_timestamp_s)}</h3><div className="sl-metrics"><div><span>Knee angle</span><strong>{metric(activeRep.bottom_knee_angle_deg,"°")}</strong></div><div><span>Hip angle proxy</span><strong>{metric(activeRep.bottom_hip_angle_proxy_deg,"°")}</strong></div><div><span>Torso to image horizontal</span><strong>{metric(activeRep.bottom_torso_to_image_horizontal_deg,"°")}</strong></div><div><span>Usable pose samples</span><strong>{activeRep.valid_sample_count}/{activeRep.total_sample_count}</strong></div></div><p className="sl-small">{activeRep.angle_jump_samples.length} angle jump flags · {activeRep.missing_or_unusable_samples.length} missing or unusable samples. These measurements are descriptive, not acceptance thresholds.</p></>}
          </section>
        </div>
        {activeRep&&reviewRule&&<ReviewPanel key={`${videoId}-${repId}-${reviewRule}`} report={report} rep={activeRep} rule={reviewRule} videoId={videoId} disabled={busy} onClose={()=>setReviewRule(null)} onSeek={seek} onSave={review=>void reassess([...reviews.filter(r=>r.rep_id!==review.rep_id||r.rule_id!==review.rule_id),review])}/>}
        <section className="sl-card sl-findings"><div className="sl-row sl-between"><div><h2>{repId===null?"Set-level findings":`Rep ${repId} findings`}</h2><p>Each finding links its evidence to the assigned reference.</p></div><label className="sl-label sl-filter">Filter results<select value={filter} onChange={e=>setFilter(e.target.value as "all"|Verdict)}><option value="all">All results</option>{Object.entries(titles).map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label></div>
          {findings.length===0?<p className="sl-notice">No findings match this filter.</p>:findings.map(f=><FindingCard key={f.rule_id} finding={f} onSeek={seek} onReview={openReview} busy={busy} onRemove={()=>void reassess(reviews.filter(r=>r.rep_id!==f.rep_id||r.rule_id!==f.rule_id))}/>)}
        </section>
      </div>}
      <footer className="sl-footer">Reference-based movement review, not a medical or injury-risk assessment. Video processing uses browser pose inference and a local/API backend.</footer>
    </main>
  </div>;
}
