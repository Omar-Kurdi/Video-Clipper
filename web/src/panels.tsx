import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Camera, type Caption, type CaptionEdits, type Post, type Range, type StyleData, type TextStyle } from "./api";
import { exportSpeed, finalLength, type Ed } from "./Editor";
import { QuickPlayer, usePreviewWake } from "./Quick";
import { rememberVolume } from "./Volume";
import { fmt, parseTime, useDebounced } from "./util";

/* ---------- live 9:16 preview / rendered video ---------- */

/** Where each app's buttons, caption and username sit over a 1080×1920 video
 * (fractions of the frame): keep faces and captions inside. TikTok: 130/480/60/140 px;
 * Reels: Meta's 14% top, 35% bottom, 6% sides; Shorts: Google's 288/672/48/192 px. */
const SAFE_ZONES = {
  tiktok: { name: "TikTok", top: 0.068, bottom: 0.25, left: 0.056, right: 0.13 },
  reels: { name: "Reels", top: 0.14, bottom: 0.35, left: 0.06, right: 0.06 },
  shorts: { name: "Shorts", top: 0.15, bottom: 0.35, left: 0.044, right: 0.178 },
} as const;
type Guide = keyof typeof SAFE_ZONES | "off";
const GUIDE_KEY = "safe-zone-guide";

function storedGuide(): Guide {
  try { const g = localStorage.getItem(GUIDE_KEY); if (g && (g === "off" || g in SAFE_ZONES)) return g as Guide; } catch { /* storage unavailable */ }
  return "off";
}

function SafeZone({ guide }: { guide: Guide }) {
  if (guide === "off") return null;
  const z = SAFE_ZONES[guide];
  return (
    <div className="safe-zone" aria-hidden="true">
      <div className="safe-zone-box" style={{ top: `${z.top * 100}%`, bottom: `${z.bottom * 100}%`, left: `${z.left * 100}%`, right: `${z.right * 100}%` }}>
        <span>{z.name} safe area</span>
      </div>
    </div>
  );
}

/**
 * The 9:16 preview, in its own column: the cut played in the browser, a still
 * as rendered, or the rendered video. Everything is stacked, so the player's
 * controls push nothing out of the column.
 */
export function Preview({ ed, t: at, width = 270 }: { ed: Ed; t: number; width?: number }) {
  const s = ed.short;
  // preview a moment that is actually in the short when the playhead is elsewhere
  const inShort = s?.ranges.some(([a, b]) => at >= a && at <= b);
  const t = !s?.ranges.length || inShort ? at : s.ranges[0][0] + 0.5;
  type Tab = "play" | "look" | "rendered";
  const pick = (): Tab => (s?.rendered ? "rendered" : s?.ranges.length ? "play" : "look");
  const [tab, setTab] = useState<Tab>(pick);
  const [img, setImg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [guide, setGuideState] = useState<Guide>(storedGuide);
  const setGuide = (g: Guide) => { setGuideState(g); try { localStorage.setItem(GUIDE_KEY, g); } catch { /* storage unavailable */ } };
  // the translation as it reads now, so an edit to it redraws the still
  const trMark = useMemo(() => {
    let h = 0;
    for (const g of ed.translation?.segments ?? []) for (let i = 0; i < g.text.length; i++) h = (h * 31 + g.text.charCodeAt(i)) | 0;
    return h;
  }, [ed.translation]);
  // with clips, the short itself goes along: the still then shows the caption the render has at that moment
  const own = s?.ranges.length ? {
    short_id: s.id, edits: s.caption_edits ?? null,
    short: { name: s.name, ranges: s.ranges, title: s.title, style: s.style, style_data: s.style_data, min_gap: s.min_gap,
      transition: s.transition, transition_frames: s.transition_frames, zoom: s.zoom, grade: s.grade, captions: s.captions,
      speed: s.speed ?? 1, harakat: s.harakat ?? "all", caption_lang: s.caption_lang ?? "original", quran_tag: s.quran_tag ?? true,
      follow: s.follow ?? "main", even_volume: s.even_volume ?? true, fit_to: s.fit_to ?? null, caption_lang2: s.caption_lang2 ?? null },
  } : {};
  const key = useDebounced(JSON.stringify({ t: Math.round(t * 4) / 4, style: s?.style, style_data: s?.style_data,
    title: s?.title, zoom: s?.zoom, captions: s?.captions, harakat: s?.harakat, caption_lang: s?.caption_lang, quran_tag: s?.quran_tag,
    caption_lang2: s?.caption_lang2 ?? null, tr: trMark, words: ed.transcript?.words.length ?? 0, ...own }), 350);

  const sid = s?.id;
  useEffect(() => { setTab(pick()); }, [sid, ed.renderedVersion, s?.rendered]); // eslint-disable-line react-hooks/exhaustive-deps
  // a caption or a key sent to the preview: show the player that takes it
  usePreviewWake(() => { if (s?.ranges.length) setTab("play"); });
  useEffect(() => {
    if (tab !== "look" || !sid) return;
    let live = true;
    setLoading(true);
    api.preview(ed.lecture.id, JSON.parse(key)).then((url) => {
      if (!live) return URL.revokeObjectURL(url);
      setImg((old) => { if (old) URL.revokeObjectURL(old); return url; });
    }).catch(() => {}).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [key, tab, ed.lecture.id, sid]);

  const height = Math.round((width * 16) / 9);
  const zone = <SafeZone guide={guide} />;
  return (
    <div className="preview">
      <div className="preview-top">
        <div className="seg small fill" role="tablist" aria-label="Preview">
          <button type="button" role="tab" aria-selected={tab === "play"} disabled={!s?.ranges.length} title="Play the cut here, as it is now" onClick={() => setTab("play")}>Play cut</button>
          <button type="button" role="tab" aria-selected={tab === "look"} title="One frame exactly as the render draws it, at the playhead" onClick={() => setTab("look")}>Still {fmt(t, 0)}</button>
          <button type="button" role="tab" aria-selected={tab === "rendered"} disabled={!s?.rendered} title={s?.rendered ? "The rendered video" : "Render the short first"} onClick={() => setTab("rendered")}>Rendered</button>
        </div>
        <label className="guide-pick small">
          <span>Safe area</span>
          <select value={guide} onChange={(e) => setGuide(e.target.value as Guide)}>
            <option value="off">Off</option>
            {Object.entries(SAFE_ZONES).map(([k, z]) => <option key={k} value={k}>{z.name}</option>)}
          </select>
        </label>
        {tab === "rendered" && s?.stale && <p className="small stale" role="status">Changed since this render. Render again to include the changes.</p>}
        {tab === "rendered" && s?.rendered && (
          <a className="btn small" href={api.shortVideoUrl(ed.lecture.id, s.id) + "?download=true"} download>Download MP4</a>
        )}
      </div>
      <div className="preview-stage">
      {tab === "play" && s?.ranges.length ? <QuickPlayer ed={ed} width={width} overlay={zone} /> : (
      <div className="phone-frame" style={{ width, height }}>
        {tab === "rendered" && s?.rendered ? (
          <video key={ed.renderedVersion} src={api.shortVideoUrl(ed.lecture.id, s.id, ed.renderedVersion)} ref={rememberVolume} controls playsInline />
        ) : img ? (
          <img src={img} alt="Preview of the short at the current time" className={loading ? "loading" : ""} />
        ) : (
          <div className="ph">Loading preview…</div>
        )}
        {zone}
      </div>)}
      </div>
    </div>
  );
}

/* ---------- estimate tiles ---------- */

export function Stats({ ed }: { ed: Ed }) {
  const e = ed.estimate;
  return (
    <div className="stats">
      <div><b>{e ? fmt(e.selected, 0) : "0:00"}</b><span>selected</span></div>
      <div><b className="good">{e ? fmt(finalLength(ed), 0) : "0:00"}</b><span>{exportSpeed(ed) !== 1 ? `exported at ${exportSpeed(ed).toFixed(2)}×` : "after cuts"}</span></div>
      <div><b>{e ? e.cuts : 0}</b><span>pause cuts</span></div>
    </div>
  );
}

/* ---------- ranges of the current short ---------- */

function TimeField({ value, onChange, label }: { value: number; onChange: (v: number) => void; label: string }) {
  const [text, setText] = useState(fmt(value, 2));
  useEffect(() => setText(fmt(value, 2)), [value]);
  return (
    <input className="time" aria-label={label} value={text} onChange={(e) => setText(e.target.value)}
      onBlur={() => { const v = parseTime(text); if (v != null) onChange(v); else setText(fmt(value, 2)); }}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
  );
}

/** The short's clips as one row under the timeline, in order, each editable. */
export function ClipStrip({ ed, onPlay }: { ed: Ed; onPlay: (r: Range) => void }) {
  const s = ed.short;
  if (!s) return null;
  const set = (i: number, r: Range) => {
    const ranges = s.ranges.map((x, k) => (k === i ? ([Math.min(r[0], r[1]), Math.max(r[0], r[1])] as Range) : x));
    ed.update({ ranges });
  };
  return (
    <div className="clip-strip">
      <label className="name-edit" title="Rename this short">
        <span className="sr">Short name</span>
        <input value={s.name} onChange={(e) => ed.update({ name: e.target.value })} />
      </label>
      {s.ranges.length === 0 ? <span className="muted small">No clips yet. Select a moment, then press Add.</span> : (
        <ol className="clip-list" aria-label={`Clips in ${s.name}`}>
          {s.ranges.map((r, i) => (
            <li key={i}>
              <span className="idx">{i + 1}</span>
              <TimeField label={`Clip ${i + 1} start`} value={r[0]} onChange={(v) => set(i, [v, r[1]])} />
              <span aria-hidden="true">–</span>
              <TimeField label={`Clip ${i + 1} end`} value={r[1]} onChange={(v) => set(i, [r[0], v])} />
              <span className="muted">{(r[1] - r[0]).toFixed(1)}s</span>
              <button type="button" className="icon" aria-label={`Play clip ${i + 1}`} onClick={() => onPlay(r)}>▶</button>
              <button type="button" className="icon" aria-label={`Remove clip ${i + 1}`} onClick={() => ed.update({ ranges: s.ranges.filter((_, k) => k !== i) })}>✕</button>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** One line of help; the rest behind "More". */
function Help({ children, more }: { children: React.ReactNode; more?: React.ReactNode }) {
  return (
    <div className="help">
      {children}
      {more && <details><summary>More</summary>{more}</details>}
    </div>
  );
}

/* ---------- pauses ---------- */

export function PausesPanel({ ed }: { ed: Ed }) {
  const s = ed.short;
  if (!s) return null;
  const ms = Math.round((s.transition_frames / (ed.lecture.fps || 25)) * 1000);
  return (
    <div className="panel">
      <div className="row"><label htmlFor="gap">Cut pauses longer than</label><span className="val">{s.min_gap.toFixed(2)} s</span></div>
      <input id="gap" type="range" min={0.2} max={1.5} step={0.05} value={s.min_gap} onChange={(e) => ed.update({ min_gap: +e.target.value })} />
      <Help>How the moments either side of a cut pause are joined:</Help>
      <fieldset>
        <legend className="sr">Transition at each cut</legend>
        <div className="seg fill">
          {(["morph", "fade", "cut"] as const).map((t) => (
            <button key={t} type="button" aria-pressed={s.transition === t} onClick={() => ed.update({ transition: t })}>
              {t === "morph" ? "Morph" : t === "fade" ? "Fade" : "Jump cut"}
            </button>
          ))}
        </div>
      </fieldset>
      <Help more={s.transition === "morph" ? "The speaker's head and hands are smoothly moved from one position to the other, so the join looks like natural movement instead of a jump." : undefined}>
        {s.transition === "morph" && "Morph: the speaker moves smoothly into place."}
        {s.transition === "fade" && "Fade: a quick dissolve between the two moments."}
        {s.transition === "cut" && "Jump cut: the picture switches instantly."}
      </Help>
      {s.transition !== "cut" && <>
        <div className="row"><label htmlFor="len">Blend length</label><span className="val">{s.transition_frames} frames · {ms} ms</span></div>
        <input id="len" type="range" min={2} max={10} step={1} value={s.transition_frames} onChange={(e) => ed.update({ transition_frames: +e.target.value })} />
        <div className="blend-viz" aria-hidden="true">
          <span className="a">before</span>
          <span className="mix" style={{ flexBasis: `${s.transition_frames * 9}%` }}>{s.transition === "morph" ? "morph" : "blend"}</span>
          <span className="b">after</span>
        </div>
        <Help more={<>Short (2–3 frames) is quick and almost invisible, close to a jump cut. Longer (6–10) is softer, but you may notice the blend. Check one with "Check a cut exactly" under the preview.</>}>
          How long the join takes. 4 is a good start.
        </Help>
      </>}
      <p className="muted small">Camera changes are always clean hard cuts, with the crop switching on the exact frame.</p>
    </div>
  );
}

/* ---------- export ---------- */

export function ExportPanel({ ed }: { ed: Ed }) {
  const s = ed.short;
  if (!s) return null;
  return (
    <div className="panel">
      <label className="check"><input type="checkbox" checked={!!s.fit_to}
        onChange={(e) => ed.update({ fit_to: e.target.checked ? 60 : null })} />Fit into a length</label>
      {s.fit_to ? (
        <>
          <div className="row">
            <label htmlFor="xfit">Length</label>
            <span className="val">{fmt(s.fit_to, 0)}</span>
          </div>
          <input id="xfit" type="range" min={15} max={180} step={5} value={s.fit_to} onChange={(e) => ed.update({ fit_to: +e.target.value })} />
          <FitResult ed={ed} />
        </>
      ) : (
        <>
          <div className="row"><label htmlFor="xspeed">Export speed</label><span className="val">{(s.speed ?? 1).toFixed(2)}×</span></div>
          <input id="xspeed" type="range" min={0.75} max={2} step={0.05} value={s.speed ?? 1} onChange={(e) => ed.update({ speed: +e.target.value })} />
          <Help more={<>To only <i>watch</i> faster, use the speed buttons on the players instead.</>}>
            Speeds up the exported video; the voice keeps its pitch.
          </Help>
        </>
      )}
      <label className="check"><input type="checkbox" checked={s.even_volume ?? true}
        onChange={(e) => ed.update({ even_volume: e.target.checked })} />Even out the volume</label>
      <Help>Brings the sound to the level YouTube, TikTok and Instagram play shorts at (−14 LUFS), so a quiet lecture isn't quieter than the videos around it.</Help>
    </div>
  );
}

/** What "Fit into" did: shorter pauses first, then a faster export (voice pitch kept). */
function FitResult({ ed }: { ed: Ed }) {
  const f = ed.estimate?.fit;
  if (!f) return <p className="small muted">Working it out…</p>;
  const steps = [
    f.min_gap < (ed.short?.min_gap ?? 0.4) ? `pauses over ${f.min_gap.toFixed(2)} s cut` : null,
    f.speed > (ed.short?.speed ?? 1) + 0.001 ? `${f.speed.toFixed(2)}× faster, same voice pitch` : null,
  ].filter(Boolean);
  return (
    <p className={`small ${f.fits ? "muted" : "err-text"}`}>
      {f.before <= f.target ? `Already ${fmt(f.before, 0)}: nothing to change.`
        : f.fits ? `${fmt(f.before, 0)} → ${fmt(f.final, 0)}: ${steps.join(", ")}.`
        : `Can't fit: even with ${steps.join(" and ")} it's ${fmt(f.final, 0)}. Shorten the clips or pick a longer length (${f.speed.toFixed(1)}× is the most it speeds up).`}
    </p>
  );
}

/** After rendering: the post text, and posting to your channels. */
export function PostPanel({ ed }: { ed: Ed }) {
  const s = ed.short;
  if (!s) return null;
  return (
    <div className="panel">
      {!s.rendered && <p className="muted small">Render {s.name} first; then post it from here.</p>}
      <PostText ed={ed} />
      <PostYoutube ed={ed} />
    </div>
  );
}

/** Upload the rendered short to the user's own YouTube channel. */
function PostYoutube({ ed }: { ed: Ed }) {
  const s = ed.short!;
  const [yt, setYt] = useState<{ configured: boolean; connected: boolean; channel: string | null } | null>(null);
  const [privacy, setPrivacy] = useState("private");
  const [when, setWhen] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);  // clicked, and not in the job list yet
  const refresh = () => api.youtube().then(setYt).catch(() => {});
  useEffect(() => {
    refresh();
    window.addEventListener("focus", refresh); // back from Google's sign-in tab
    return () => window.removeEventListener("focus", refresh);
  }, []);
  const job = ed.jobs.find((j) => j.short_id === s.id && j.kind === "publish");
  const running = job && (job.status === "queued" || job.status === "running");
  const done = s.published?.youtube;
  useEffect(() => { if (job?.status === "error") refresh(); }, [job?.status]); // a lapsed sign-in disconnects
  if (!yt) return null;
  const post = async () => {
    if (sending) return;
    setErr(null); setSending(true);
    try { await ed.publish(privacy, when ? new Date(when).getTime() / 1000 : null); }
    catch (e) { setErr((e as Error).message); }
    finally { setSending(false); }
  };
  return (
    <div className="post-text">
      <div className="row"><b>YouTube</b>
        {yt.connected && <span className="small muted">{yt.channel ?? "connected"} · <button type="button" className="link small" onClick={() => api.youtubeDisconnect().then(setYt)}>Disconnect</button></span>}
      </div>
      {!yt.configured ? (
        <Help more="In Google Cloud: create a project, enable the YouTube Data API v3, create an OAuth client of type Desktop app, then put GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.local and restart. See the README.">
          Set up a Google OAuth client to post to your channel.
        </Help>
      ) : !yt.connected ? (
        <a className="btn small" href="/api/publish/youtube/connect" target="_blank" rel="noreferrer">Connect YouTube channel</a>
      ) : (
        <>
          <label className="field"><span className="small muted">Visibility</span>
            <select value={privacy} onChange={(e) => setPrivacy(e.target.value)} disabled={!!when}>
              <option value="private">Private</option><option value="unlisted">Unlisted</option><option value="public">Public</option>
            </select></label>
          <label className="field"><span className="small muted">Publish at (optional)</span>
            <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>
          {when && <p className="small muted">Scheduled videos stay private until that time, then YouTube makes them public. Clear the time to pick another visibility. <button type="button" className="link small" onClick={() => setWhen("")}>Clear time</button></p>}
          {s.stale && <p className="small stale">{s.name} was changed after it was rendered. This posts the old render: render it again first to include the changes.</p>}
          <button type="button" className="btn small primary" disabled={!s.rendered || !!running || sending} onClick={post}
            title={!s.rendered ? "Render the short first" : undefined}>
            {sending && !running ? "Starting…" : running ? `Uploading… ${Math.round((job!.progress ?? 0) * 100)}%` : when ? "Schedule on YouTube" : "Post to YouTube"}
          </button>
          {done && <p className="small">Posted{done.publish_at ? `, goes public ${new Date(done.publish_at * 1000).toLocaleString()}` : ` (${done.privacy})`}: <a href={done.url} target="_blank" rel="noreferrer">{done.url}</a></p>}
        </>
      )}
      {job?.status === "error" && <p className="small err-text">{job.message}</p>}
      {err && <p className="small err-text">{err}</p>}
    </div>
  );
}

/** Title, description and hashtags to publish the short with. */
function PostText({ ed }: { ed: Ed }) {
  const s = ed.short!;
  const post = s.post ?? { title: "", description: "", hashtags: [] };
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const set = (p: Partial<Post>) => ed.update({ post: { ...post, ...p } });
  const [waited, setWaited] = useState(0);  // seconds Gemini has been writing
  useEffect(() => {
    if (!busy) return;
    setWaited(0);
    const t0 = Date.now();
    const id = setInterval(() => setWaited(Math.round((Date.now() - t0) / 1000)), 1000);
    return () => clearInterval(id);
  }, [busy]);
  const write = async () => {
    setBusy(true); setErr(null);
    try { ed.update({ post: (await api.describeShort(ed.lecture.id, s.id)).post ?? null }); }
    catch (e) { setErr(`Couldn't write it: ${(e as Error).message}`); }
    finally { setBusy(false); }
  };
  const text = [post.title, post.description, post.hashtags.map((h) => `#${h}`).join(" ")].filter(Boolean).join("\n\n");
  const why = !ed.writer ? "Needs a Gemini key (GEMINI_API_KEY in .env) or the local model in Ollama" : !ed.transcript ? "Transcribe the video first"
    : !s.ranges.length ? "Add a clip first" : undefined;
  return (
    <div className="post-text">
      <div className="row"><b>Post text</b>
        <button type="button" className="btn small" disabled={busy || !!why} title={why} onClick={write}>
          {busy ? `Writing… ${waited} s` : post.title ? "Write again" : "Write the post text"}
        </button>
      </div>
      {why && <p className="small muted">{why}.</p>}
      {busy && waited >= 15 && <p className="small muted" role="status">Gemini is slow right now. If it doesn't answer within about a minute and a half, the local model writes it instead (another minute or so), or this says why not.</p>}
      {err && <p className="small err-text" role="alert">{err}</p>}
      <label className="field"><span className="small muted">Title</span>
        <input type="text" dir="auto" value={post.title} maxLength={100} placeholder="Shown above the video"
          onChange={(e) => set({ title: e.target.value })} /></label>
      <label className="field"><span className="small muted">Description</span>
        <textarea dir="auto" rows={3} value={post.description} onChange={(e) => set({ description: e.target.value })} /></label>
      <label className="field"><span className="small muted">Hashtags</span>
        <input type="text" dir="auto" value={post.hashtags.map((h) => `#${h}`).join(" ")} placeholder="#reminder #quran"
          onChange={(e) => set({ hashtags: e.target.value.split(/[\s,]+/).map((h) => h.replace(/^#/, "")).filter(Boolean) })} /></label>
      <button type="button" className="btn small" disabled={!text} onClick={() => {
        navigator.clipboard?.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }).catch(() => {});
      }}>{copied ? "Copied" : "Copy all"}</button>
    </div>
  );
}

/* ---------- framing ---------- */

export function cropWidth(ed: Ed, zoom: number) {
  const W = ed.lecture.width ?? 1920, H = ed.lecture.height ?? 1080;
  return ((H / zoom) * 9) / 16 / W;
}

/** Thumbnail of one camera with its 9:16 frame; drag the frame to set it by hand. */
function CameraCard({ ed, cam, index }: { ed: Ed; cam: Camera; index: number }) {
  const shortZoom = ed.short?.zoom ?? 1;
  const [zoomDraft, setZoomDraft] = useState<number | null>(null);
  const zoom = zoomDraft ?? cam.zoom ?? shortZoom;
  const cw = Math.min(1, cropWidth(ed, zoom));
  const current = cam.manual?.x ?? cam.auto?.x ?? 0.5;
  const [drag, setDragState] = useState<number | null>(null);
  const dragRef = useRef<number | null>(null);
  const setDrag = (v: number | null) => { dragRef.current = v; setDragState(v); };
  const x = drag ?? current;
  const left = Math.min(1 - cw, Math.max(0, x - cw / 2));
  const fromEvent = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    return Math.min(1 - cw / 2, Math.max(cw / 2, (e.clientX - r.left) / r.width));
  };
  return (
    <li className="cam-card">
      <div className="cam-thumb" style={{ backgroundImage: `url(${api.cameraThumb(ed.lecture.id, cam.id)})` }}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); setDrag(fromEvent(e)); }}
        onPointerMove={(e) => dragRef.current != null && setDrag(fromEvent(e))}
        onPointerUp={(e) => {
          if (dragRef.current == null) return;
          const nx = fromEvent(e);
          ed.setFraming(cam.id, { x: Math.round(nx * 1000) / 1000, y: cam.manual?.y ?? cam.auto?.y ?? 0.36 });
          setDrag(null);
        }}
        role="slider" aria-label={`Camera ${index + 1} framing`} aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={Math.round(x * 100)} tabIndex={0}
        onKeyDown={(e) => {
          const step = e.shiftKey ? 0.05 : 0.01;
          if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
            e.preventDefault();
            const nx = Math.min(1 - cw / 2, Math.max(cw / 2, current + (e.key === "ArrowLeft" ? -step : step)));
            ed.setFraming(cam.id, { x: Math.round(nx * 1000) / 1000, y: cam.manual?.y ?? cam.auto?.y ?? 0.36 });
          }
        }}>
        <div className={`cam-box ${cam.manual ? "manual" : ""}`} style={{ left: `${left * 100}%`, width: `${cw * 100}%` }} />
      </div>
      <div className="cam-meta">
        <b>Camera {index + 1}</b>
        <span className="muted small">{cam.share >= 0.01 ? `${Math.round(cam.share * 100)}%` : "<1%"} of the video · {cam.has_speaker ? "speaker found" : "speaker not recognised"}</span>
        <span className="small">{cam.manual ? "Your framing (follows this angle even when the camera moves)" : cam.has_speaker ? "Auto: locked on the speaker" : "Auto: centred. Drag the frame to place it"}</span>
        {cam.manual && <button type="button" className="link small" onClick={() => ed.setFraming(cam.id, null)}>Reset position to auto</button>}
        <div className="row cam-zoom">
          <label htmlFor={`camzoom${cam.id}`}>Zoom for this camera</label>
          <span className="val">{cam.zoom == null && zoomDraft == null ? `same as short (${shortZoom.toFixed(2)}×)` : `${zoom.toFixed(2)}×`}</span>
        </div>
        <input id={`camzoom${cam.id}`} type="range" min={0.6} max={1.6} step={0.05} value={zoom}
          onChange={(e) => setZoomDraft(+e.target.value)}
          onPointerUp={() => { if (zoomDraft != null) { ed.setCameraZoom(cam.id, zoomDraft); setZoomDraft(null); } }}
          onKeyUp={() => { if (zoomDraft != null) { ed.setCameraZoom(cam.id, zoomDraft); setZoomDraft(null); } }} />
        {cam.zoom != null && <button type="button" className="link small" onClick={() => ed.setCameraZoom(cam.id, null)}>Use the short's zoom</button>}
      </div>
    </li>
  );
}

/** Seen only once, and not added by hand. */
export const isMinor = (c: Camera) => c.count < 2 && !c.added;

/** Cameras by how much of the video they cover; one-off shots come last. */
export function sortedCameras(ed: Ed): Camera[] {
  const rank = (c: Camera) => (isMinor(c) ? c.count : c.count + 1);  // the ones added by hand come before one-off shots
  return [...(ed.cameras?.cameras ?? [])].sort((a, b) => rank(b) - rank(a));
}

export function FramingPanel({ ed }: { ed: Ed }) {
  const [showAll, setShowAll] = useState(false);
  const s = ed.short;
  if (!s) return null;
  // every angle seen at least twice; one-off shots (often cutaways) are listed on request
  const all = sortedCameras(ed);
  const minor = all.filter(isMinor).length;
  const cams = showAll ? all : all.filter((c) => !isMinor(c));
  return (
    <div className="panel">
      <div className="row"><label htmlFor="zoom">Zoom (all cameras)</label><span className="val">{s.zoom < 1 ? "wider " : s.zoom > 1 ? "closer " : ""}{s.zoom.toFixed(2)}×</span></div>
      <input id="zoom" type="range" min={0.6} max={1.6} step={0.05} value={s.zoom} onChange={(e) => ed.update({ zoom: +e.target.value })}
        list="zoom-marks" />
      <datalist id="zoom-marks"><option value="1" /></datalist>
      <div className="range-ends small muted"><span>← wider (zoom out)</span><span>closer (zoom in) →</span></div>
      <Help more={s.zoom < 1 ? "More of the scene fits, so the speaker moving left or right is less noticeable. The space above and below is filled with a blurred copy of the picture."
          : s.zoom > 1 ? "Very high zoom can look soft, because the picture is enlarged." : undefined}>
        {s.zoom < 1 ? "Zoomed out: the video no longer fills the screen top to bottom."
          : s.zoom > 1 ? "Zoomed in: a tighter shot of the speaker."
          : "1× uses the full height of the video."}
      </Help>
      <fieldset className="follow-pick">
        <legend>Who to frame</legend>
        <label className="check"><input type="radio" name="follow" checked={(s.follow ?? "main") === "main"}
          onChange={() => ed.update({ follow: "main" })} />The main speaker</label>
        <label className="check"><input type="radio" name="follow" checked={s.follow === "talking"}
          onChange={() => ed.update({ follow: "talking" })} />Whoever is talking</label>
      </fieldset>
      <Help more="For podcasts and interviews with two or more people in the same shot: the frame cuts to the person whose mouth moves with the voice, and holds still for their whole turn. Shown in the rendered short; the quick preview keeps following the main speaker.">
        {s.follow === "talking" ? "Cuts to the person talking when several people share a shot." : "Holds the person who is on screen most."}
      </Help>
      <div className="cams-head"><b>Cameras</b>
        <Help more="The main speaker is recognised in every shot and held in place. A frame you set applies to every shot from that camera.">Drag a frame to set a camera by hand.</Help>
      </div>
      {!ed.cameras || ed.cameras.status === "analyzing" ? (
        <p className="muted small">Finding the cameras and the speaker… (about a minute per hour of video)</p>
      ) : (
        <ul className="cam-list">
          {cams.map((c, i) => <CameraCard key={c.id} ed={ed} cam={c} index={i} />)}
        </ul>
      )}
      {minor > 0 && (
        <p className="muted small">
          {showAll ? `${minor} one-off shots (seen only briefly) are listed last.` : `${minor} one-off shots (seen only briefly) are framed automatically.`}{" "}
          <button type="button" className="link small" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
            {showAll ? "Hide them" : "Show them"}
          </button>
        </p>
      )}
    </div>
  );
}

/* ---------- captions & name plate ---------- */

const PRESET_LABEL: Record<string, string> = { box: "Box", pill: "Pill", outline: "Outline", phrase: "Phrase", minimal: "Minimal" };

export function effectiveData(ed: Ed): StyleData {
  const s = ed.short!;
  if (s.style_data) return s.style_data;
  const custom = ed.styles?.custom[s.style];
  return custom ?? { base: s.style };
}

export function effectiveCaption(ed: Ed, part: "captions" | "title" = "captions"): TextStyle | null {
  if (!ed.styles) return null;
  const d = effectiveData(ed);
  const base = ed.styles.presets[d.base ?? "box"] ?? ed.styles.presets.box;
  return { ...base[part], ...(d[part] ?? {}) };
}

/** Vertical position as a height from the middle of the screen: 0 = centre,
 * positive = up, negative = down (stored as the 0..1 top-down fraction). */
function HeightSlider({ label, y, onChange }: { label: string; y: number; onChange: (y: number) => void }) {
  const h = Math.round((0.5 - y) * 100);
  return (
    <label className="field">
      <span className="row"><span>{label}</span><span className="val">{h > 0 ? `+${h} (above centre)` : h < 0 ? `${h} (below centre)` : "0 (centre)"}</span></span>
      <input type="range" min={-45} max={45} step={1} value={h} onChange={(e) => onChange(Math.round((0.5 - +e.target.value / 100) * 1000) / 1000)} />
    </label>
  );
}

export function CaptionsPanel({ ed, compact }: { ed: Ed; compact?: boolean }) {
  const s = ed.short;
  if (!s || !ed.styles) return null;
  const cap = effectiveCaption(ed)!;
  const data = effectiveData(ed);
  const names = [...Object.keys(ed.styles.presets), ...Object.keys(ed.styles.custom)];

  const base = data.base ?? (s.style in ed.styles!.presets ? s.style : "box");
  const patch = (p: Partial<TextStyle>) =>
    ed.update({ style_data: { ...data, base, captions: { ...(data.captions ?? {}), ...p } } });
  const patchTitle = (p: Partial<TextStyle>) =>
    ed.update({ style_data: { ...data, base, title: { ...(data.title ?? {}), ...p } } });
  const plate = effectiveCaption(ed, "title")!;

  return (
    <div className="panel">
      <label className="field">Captions
        <select value={!s.captions ? "none" : s.caption_lang2 ? "both" : s.caption_lang ?? "original"}
          onChange={(e) => ed.update(e.target.value === "none" ? { captions: false }
            : e.target.value === "both" ? { captions: true, caption_lang: "original", caption_lang2: ed.translationLang }
            : { captions: true, caption_lang: e.target.value, caption_lang2: null })}>
          <option value="none">None: just the clip, no transcript needed</option>
          <option value="original">As spoken ({ed.translationLang === "en" ? "Arabic" : "English"})</option>
          <option value={ed.translationLang} disabled={!ed.translation}>
            {ed.translationLang === "en" ? "English" : "Arabic"} translation{ed.translation ? "" : " (translate the transcript first)"}
          </option>
          <option value="both" disabled={!ed.translation}>
            Both: {ed.translationLang === "en" ? "Arabic, English under it" : "English, Arabic under it"}{ed.translation ? "" : " (translate first)"}
          </option>
        </select>
      </label>
      {!compact && <h4 className="group-head first">Style</h4>}
      <div className="presets" role="radiogroup" aria-label="Caption style">
        {names.map((n) => (
          <button key={n} type="button" role="radio" aria-label={`${PRESET_LABEL[n] ?? n} style`} aria-checked={s.style === n && !s.style_data}
            className={`preset preset-${n in PRESET_LABEL ? n : "custom"}`} onClick={() => ed.update({ style: n, style_data: null })}>
            <span>{PRESET_LABEL[n] ?? n}</span>
          </button>
        ))}
      </div>
      {s.style_data && <p className="muted small">Customised from {PRESET_LABEL[data.base ?? "box"] ?? data.base}. <button type="button" className="link" onClick={() => ed.update({ style_data: null })}>Reset</button></p>}
      <label className="field">Name plate
        <input dir="auto" value={s.title ?? ""} placeholder="e.g. speaker name" onChange={(e) => ed.update({ title: e.target.value || null })} />
      </label>
      {s.title && <>
        <HeightSlider label="Name plate height" y={plate.y} onChange={(y) => patchTitle({ y })} />
        <label className="field">Name plate size {plate.size}<input type="range" min={24} max={80} step={2} value={plate.size} onChange={(e) => patchTitle({ size: +e.target.value })} /></label>
      </>}
      {s.captions && <HeightSlider label="Caption height" y={cap.y} onChange={(y) => patch({ y })} />}
      {!compact && s.captions && <h4 className="group-head">Text</h4>}
      {s.captions && <label className="check" title="While a recognised Quran verse is quoted, a small line above the captions names the surah and the ayah being recited">
        <input type="checkbox" checked={s.quran_tag ?? true} onChange={(e) => ed.update({ quran_tag: e.target.checked })} />
        Show surah and ayah when a verse is quoted
      </label>}
      {s.captions && (s.caption_lang ?? "original") === "original" && <label className="field">Harakat (tashkeel) in captions
        <select value={s.harakat ?? "all"} onChange={(e) => ed.update({ harakat: e.target.value as "all" | "quran" | "none" })}>
          <option value="all">Show everywhere</option>
          <option value="quran">Only in Quran quotations</option>
          <option value="none">Hide</option>
        </select>
      </label>}
      {(
        <details open={!compact}>
          <summary>Customise look</summary>
          <div className="grid2">
            <label className="field">Text<input type="color" value={cap.color} onChange={(e) => patch({ color: e.target.value })} /></label>
            <label className="field">Spoken word
              <span className="inline">
                <input type="checkbox" aria-label="Highlight the spoken word" checked={!!cap.highlight} onChange={(e) => patch({ highlight: e.target.checked ? "#FFD54A" : null })} />
                <input type="color" disabled={!cap.highlight} value={cap.highlight ?? "#FFD54A"} onChange={(e) => patch({ highlight: e.target.value })} />
              </span>
            </label>
            <label className="field">Background
              <span className="inline">
                <input type="checkbox" aria-label="Show background box" checked={cap.box} onChange={(e) => patch({ box: e.target.checked })} />
                <input type="color" disabled={!cap.box} value={cap.box_color} onChange={(e) => patch({ box_color: e.target.value })} />
              </span>
            </label>
            <label className="field">Opacity {Math.round(cap.box_opacity * 100)}%<input type="range" min={0} max={1} step={0.05} value={cap.box_opacity} disabled={!cap.box} onChange={(e) => patch({ box_opacity: +e.target.value })} /></label>
            <label className="field">Size {cap.size}<input type="range" min={36} max={110} step={2} value={cap.size} onChange={(e) => patch({ size: +e.target.value })} /></label>
            <label className="field">Corners {cap.radius}<input type="range" min={0} max={60} step={2} value={cap.radius} onChange={(e) => patch({ radius: +e.target.value })} /></label>
            <label className="field">Outline {cap.outline}<input type="range" min={0} max={12} step={1} value={cap.outline} onChange={(e) => patch({ outline: +e.target.value })} /></label>
            <label className="field" title="As spoken: each caption ends where the speaker pauses or a new phrase starts, never inside a name or a formula such as صلى الله عليه وسلم; a cut or a transition starts a new caption. Nothing to set.">Split captions
              <select value={cap.split ?? "words"} onChange={(e) => patch({ split: e.target.value as "words" | "pauses" })}>
                <option value="words">By word count</option>
                <option value="pauses">As spoken (automatic)</option>
              </select>
            </label>
            {(cap.split ?? "words") === "words" && <>
              <label className="field">Words per caption {cap.max_words}<input type="range" min={1} max={10} step={1} value={cap.max_words} onChange={(e) => patch({ max_words: +e.target.value, max_chars: 8 * +e.target.value })} /></label>
              <label className="field">Longest caption {cap.max_seconds ? `${cap.max_seconds.toFixed(1)} s` : "no limit"}
                <input type="range" min={0} max={6} step={0.5} value={cap.max_seconds ?? 0}
                  onChange={(e) => patch({ max_seconds: +e.target.value })} /></label>
            </>}
            <label className="field">Font
              <select value={cap.font} onChange={(e) => { patch({ font: e.target.value }); }}>
                <option value="Noto Sans Arabic:style=Bold">Noto Sans Arabic Bold</option>
                <option value="Noto Naskh Arabic:style=Bold">Noto Naskh Arabic Bold</option>
                <option value="Vazirmatn:style=Bold">Vazirmatn Bold</option>
                <option value="Amiri:style=Bold">Amiri Bold</option>
              </select>
            </label>
          </div>
          <SaveStyle ed={ed} />
        </details>
      )}
      {!compact && <h4 className="group-head">Finish</h4>}
      <label className="check"><input type="checkbox" checked={s.grade} onChange={(e) => ed.update({ grade: e.target.checked })} />Colour grade</label>
      <Help more="A little more contrast and colour, slight sharpening, and gently darkened corners. Leave it off to keep the original colours.">
        A punchier look. Shows in the rendered video only.
      </Help>
    </div>
  );
}

/** Keep a customised look under a name, to use it in other shorts. The name is asked for here, not in a browser popup. */
function SaveStyle({ ed }: { ed: Ed }) {
  const [name, setName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const customised = !!ed.short?.style_data;
  if (name == null || !customised) {
    return <button type="button" className="btn small" disabled={!customised}
      title={customised ? undefined : "Change something in this look first"}
      onClick={() => { setErr(null); setName("my-style"); }}>Save as my style</button>;
  }
  const ok = /^[A-Za-z0-9_-]{1,40}$/.test(name);
  const replaces = !!ed.styles && name in ed.styles.custom;
  const save = async () => {
    setBusy(true); setErr(null);
    try {
      await api.saveStyle(name, effectiveData(ed));
      ed.refreshStyles();
      ed.update({ style: name, style_data: null });
      setName(null);
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <form className="cap-edit style-save" onSubmit={(e) => { e.preventDefault(); if (ok && !busy) save(); }}>
      <input autoFocus value={name} maxLength={40} aria-label="Name for this look" aria-invalid={!ok} disabled={busy} spellCheck={false}
        onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setName(null); } }} />
      <button type="submit" className="btn small primary" disabled={!ok || busy}>{busy ? "Saving…" : replaces ? "Replace" : "Save"}</button>
      <button type="button" className="btn small" onClick={() => setName(null)}>Cancel</button>
      <span className={`small ${err || !ok ? "err-text" : "muted"}`} role={err ? "alert" : undefined}>
        {err ?? (!ok ? "Letters, digits, - and _ only, no spaces." : replaces ? `Replaces your style “${name}”.` : "Saved with your other styles, for any short.")}
      </span>
    </form>
  );
}

/* ---------- one-line summaries of each settings section ---------- */

export type Section = "pauses" | "look" | "text" | "framing" | "export" | "post";

export function summary(ed: Ed, sec: Section): string {
  const s = ed.short;
  if (!s) return "";
  if (sec === "pauses") {
    const how = s.transition === "morph" ? "Morph" : s.transition === "fade" ? "Fade" : "Jump cut";
    return `Over ${s.min_gap.toFixed(2)} s · ${how}${s.transition !== "cut" ? `, ${s.transition_frames} frames` : ""}`;
  }
  if (sec === "look") {
    const base = s.style_data ? `${PRESET_LABEL[s.style_data.base ?? "box"] ?? s.style_data.base} (customised)` : PRESET_LABEL[s.style] ?? s.style;
    const spoken = ed.translationLang === "en" ? "Arabic" : "English";
    const original = (s.caption_lang ?? "original") === "original";
    const harakat = { all: "harakat everywhere", quran: "harakat in Quran only", none: "no harakat" }[s.harakat ?? "all"];
    const both = s.caption_lang2 ? ` + ${ed.translationLang === "en" ? "English" : "Arabic"} under it` : "";
    const caps = !s.captions ? "No captions" : `${base} · ${original ? `${spoken}${both}, ${harakat}` : ed.translationLang === "en" ? "English" : "Arabic"}`;
    return caps + (s.grade ? " · graded" : "");
  }
  if (sec === "text") {
    if (!s.captions) return "Captions off";
    const n = ed.captions?.captions.length;
    return n == null ? "" : `${n} caption${n === 1 ? "" : "s"}, word for word`;
  }
  if (sec === "framing") {
    const cams = (ed.cameras?.cameras ?? []).filter((c) => !isMinor(c));
    const manual = cams.filter((c) => c.manual).length;
    return `Zoom ${s.zoom.toFixed(2)}× · ${cams.length} camera${cams.length === 1 ? "" : "s"}${manual ? `, ${manual} set by hand` : ""}`;
  }
  if (sec === "post") {
    if (s.published?.youtube) return "Posted to YouTube";
    return !s.rendered ? "Render first" : s.stale ? "Changed since its render" : s.post?.title ? "Text ready" : "Ready to post";
  }
  const vol = (s.even_volume ?? true) ? "even volume" : "original volume";
  if (s.fit_to) return `Fit into ${fmt(s.fit_to, 0)} · ${vol}`;
  return `${(s.speed ?? 1) === 1 ? "Normal speed" : `${(s.speed ?? 1).toFixed(2)}× speed`} · ${vol}`;
}

/* ---------- caption text: the captions the render shows, word for word ---------- */

const NO_EDITS: CaptionEdits = { starts: [], joins: [], times: {} };

/** This short's caption edits with one change. */
export function captionEdit(ed: Ed, change: (e: CaptionEdits) => void) {
  const e = structuredClone(ed.short?.caption_edits ?? NO_EDITS);
  change(e);
  return ed.setCaptionEdits(e);
}

export function CaptionTextPanel({ ed, time, onPlay, selKey, onSelKey }: {
  ed: Ed; time: number; onPlay: (r: Range) => void; selKey: number | null; onSelKey: (k: number | null) => void;
}) {
  const caps = ed.captions;
  const [draft, setDraft] = useState<string | null>(null);
  const [trDraft, setTrDraft] = useState<{ k: number; text: string } | null>(null);  // a sentence of the translation being edited
  const [saving, setSaving] = useState(false);
  const list = useRef<HTMLOListElement>(null);
  const live = caps?.captions.find((c) => time >= c.src[0] && time < c.src[1])?.key ?? null;
  useEffect(() => {  // keep the caption on screen in view
    const k = selKey ?? live;
    if (k == null) return;
    list.current?.querySelector(`[data-key="${k}"]`)?.scrollIntoView({ block: "nearest" });
  }, [live, selKey]);
  useEffect(() => { setDraft(null); setTrDraft(null); }, [selKey]);
  if (!ed.short?.captions) return <p className="small muted pad">Captions are off for this short (Captions and look).</p>;
  if (!caps) return <p className="small muted pad">Working out the captions…</p>;
  if (!caps.captions.length) return <p className="small muted pad">Add a clip to see its captions.</p>;
  const edits = ed.short.caption_edits;
  const changed = !!edits && (edits.starts.length + edits.joins.length + Object.keys(edits.times).length > 0);
  const nWords = caps.captions.reduce((n, c) => n + c.words.length, 0);
  // the second line (a translation under each caption): one sentence often spans
  // several captions, so it is shown once, on the caption it first appears with
  const subs = caps.sub ?? [];
  const subOf = (c: Caption) => subs.find((x) => x.src[0] < c.src[1] && x.src[1] > c.src[0]) ?? null;
  const otherLang = ed.translationLang === "en" ? "English" : "Arabic";
  /** The transcript sentence a caption starts in: the translation is kept, and edited, sentence by sentence. */
  const sentenceOf = (c: Caption) => {
    const i = c.words.find((w) => w.i != null)?.i;
    const k = i == null ? -1 : ed.transcript?.segments.findIndex((g) => g.w0 <= i && i < g.w1) ?? -1;
    return k >= 0 && ed.translation?.segments[k] ? k : null;
  };
  const saveTr = async () => {
    if (!trDraft || !trDraft.text.trim()) return;
    setSaving(true);
    await ed.editTranslation(trDraft.k, trDraft.text.trim());
    setSaving(false);
    setTrDraft(null);
  };

  const save = async (c: Caption) => {
    const idx = c.words.map((w) => w.i);
    if (draft == null || idx.some((i) => i == null)) return;
    setSaving(true);
    const ok = await ed.editCaptionText(Math.min(...(idx as number[])), Math.max(...(idx as number[])) + 1, draft.trim());
    setSaving(false);
    if (ok) setDraft(null);
  };

  return (
    <div className="cap-list">
      <div className="row">
        <span className="small muted">{caps.captions.length} captions · {nWords} words, exactly as rendered{subs.length ? ` · ${otherLang} line under them` : ""}</span>
      </div>
      <div className="row">
        <span className="small muted">To split a caption, open it and click the <span aria-hidden="true">⁞</span> where the new one should start.</span>
        <span className="grow" />
        {changed && <button type="button" className="link small" onClick={() => ed.setCaptionEdits(NO_EDITS)}>Reset splits and timing</button>}
      </div>
      {!caps.editable && <p className="small muted">These captions are a translation: fix their text in the transcript's translation.</p>}
      <ol ref={list}>
        {caps.captions.map((c, n) => {
          const sel = c.key === selKey;
          const next = caps.captions[n + 1];
          const sub = subOf(c);
          const subLine = sub && (n === 0 || subOf(caps.captions[n - 1]) !== sub) ? sub.text : null;
          // open, with more than one word: the words themselves are where it is split, so they are shown once, not twice
          const splitting = sel && draft == null && c.words.length > 1;
          return (
            <li key={`${c.key}-${n}`} data-key={c.key} className={`cap-row ${sel ? "sel" : ""} ${c.key === live ? "live" : ""}`}>
              <button type="button" className="cap-main" onClick={() => { onSelKey(c.key); onPlay(c.src); }}
                title="Play this caption">
                <span className={`tc cap-time ${c.timed ? "timed" : ""}`}>{fmt(c.s, 1)}</span>
                <span className="cap-lines">
                  {!splitting && <span className="cap-text" dir="auto">{c.words.map((w) => w.w).join(" ")}</span>}
                  {subLine && <span className="cap-sub" dir="auto">{subLine}</span>}
                </span>
              </button>
              {sel && (
                <div className="cap-tools">
                  {trDraft ? (
                    <form className="cap-edit tr" onSubmit={(e) => { e.preventDefault(); saveTr(); }}>
                      <textarea dir="auto" lang={ed.translationLang} autoFocus rows={Math.max(2, Math.ceil(trDraft.text.length / 34))} value={trDraft.text}
                        disabled={saving} aria-label={`${otherLang} translation of this sentence`}
                        onChange={(e) => setTrDraft({ k: trDraft.k, text: e.target.value })}
                        onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setTrDraft(null); } if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); saveTr(); } }} />
                      <button type="submit" className="btn small primary" disabled={saving || !trDraft.text.trim()}>Save</button>
                      <button type="button" className="btn small" onClick={() => setTrDraft(null)}>Cancel</button>
                      <span className="small muted">The whole sentence's {otherLang}; it is cut into lines to follow the speech.</span>
                    </form>
                  ) : draft != null ? (
                    <form className="cap-edit" onSubmit={(e) => { e.preventDefault(); save(c); }}>
                      <input dir="auto" autoFocus value={draft} disabled={saving} aria-label="Caption text"
                        onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setDraft(null)} />
                      <button type="submit" className="btn small primary" disabled={saving || !draft.trim()}>Save</button>
                      <button type="button" className="btn small" onClick={() => setDraft(null)}>Cancel</button>
                      <span className="small muted">Saved to the transcript too.</span>
                    </form>
                  ) : (
                    <>
                      <span className="cap-split" dir="auto" hidden={!splitting} aria-label="This caption's words; the marks between them split it">
                        {c.words.map((w, k) => (
                          <span key={k}>
                            {k > 0 && (
                              <button type="button" className="cap-cut" title="Start a new caption here"
                                aria-label={`Split before ${w.w}`}
                                onClick={() => captionEdit(ed, (e) => { e.starts.push(w.t); e.joins = e.joins.filter((t) => t !== w.t); })}>⁞</button>
                            )}
                            <span>{w.w}</span>
                          </span>
                        ))}
                      </span>
                      <span className="row">
                        {caps.editable && c.words.every((w) => w.i != null) && (
                          <button type="button" className="btn small" onClick={() => setDraft(c.words.map((w) => w.raw).join(" "))}>Edit text</button>
                        )}
                        {subs.length > 0 && sentenceOf(c) != null && (
                          <button type="button" className="btn small" title={`Fix the ${otherLang} of the sentence this caption is in`}
                            onClick={() => { const k = sentenceOf(c)!; setTrDraft({ k, text: ed.translation!.segments[k].text }); }}>Edit {otherLang}</button>
                        )}
                        {next && (
                          <button type="button" className="btn small" title="Show this caption and the next one together"
                            onClick={() => captionEdit(ed, (e) => {
                              e.joins.push(next.key); e.starts = e.starts.filter((t) => t !== next.key); delete e.times[String(next.key)];
                            })}>Join with next</button>
                        )}
                        {c.timed && (
                          <button type="button" className="btn small" onClick={() => captionEdit(ed, (e) => { delete e.times[String(c.key)]; })}>
                            Reset timing</button>
                        )}
                      </span>
                    </>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
