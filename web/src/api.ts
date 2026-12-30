export type Range = [number, number];

export interface Job {
  id: string;
  kind: "download" | "analyze" | "transcribe" | "translate" | "proofread" | "fill" | "render" | "cameras" | "publish" | "retime";
  status: "queued" | "running" | "done" | "error";
  progress: number;
  stage: string;
  message: string;
  lecture_id?: string;
  short_id?: string;
  name?: string;
  created: number;
  started?: number;  // seconds (server clock), once it runs
  until?: number | null;  // when what the message says ends (a wait, a time limit): for a countdown
  result?: unknown;  // what the job returned
}

export interface Lecture {
  id: string;
  title: string;
  status: "importing" | "analyzing" | "ready" | "error";
  transcript: "none" | "running" | "ready";
  has_transcript: boolean;
  language: string | null;
  duration?: number;
  width?: number;
  height?: number;
  fps?: number;
  created: number;
  shorts: number;
  /** disk use: the lecture's own folder, and the original video it links to (imported "from this computer") */
  disk?: { bytes: number; linked: string | null; linked_bytes: number };
  job: Job | null;
}

export interface TextStyle {
  font: string;
  size: number;
  color: string;
  highlight: string | null;
  box: boolean;
  box_color: string;
  box_opacity: number;
  radius: number;
  pad_x: number;
  pad_y: number;
  outline: number;
  outline_color: string;
  shadow: number;
  y: number;
  max_words: number;
  max_chars: number;
  max_seconds?: number;  // longest a caption stays up, 0 = no limit
  lines?: number;  // a caption too wide for one line wraps onto up to this many
  phrases?: boolean;  // a caption ends where a phrase does
  split?: "words" | "pauses";  // a caption per few words, or per stretch of speech between pauses
  fade_ms: number;
}

export interface StyleData {
  base?: string;
  captions?: Partial<TextStyle>;
  title?: Partial<TextStyle>;
}

export interface ShortSettings {
  name: string;
  ranges: Range[];
  title: string | null;
  style: string;
  style_data: StyleData | null;
  min_gap: number;
  transition: "morph" | "fade" | "cut";
  transition_frames: number;
  zoom: number;
  grade: boolean;
  captions: boolean;
  speed?: number;   // export speed (voice pitch kept)
  harakat?: "all" | "quran" | "none";  // tashkeel in captions
  caption_lang?: string;  // "original", or a translation's language ("en", "ar")
  quran_tag?: boolean;    // surah and ayah on screen while a Quran verse is quoted
  follow?: "main" | "talking";  // framing: hold the main speaker, or cut to whoever is talking
  post?: Post | null;     // what to publish the short with
  even_volume?: boolean;  // level the audio to what the platforms play at
  fit_to?: number | null; // target length in seconds: cut shorter pauses, then speed up
  caption_lang2?: string | null;  // a second caption line in this language (a saved translation)
}

export interface Post { title: string; description: string; hashtags: string[]; model?: string }

export interface Moment { s: number; e: number; title: string; reason: string }

/** One caption exactly as the render burns it in. s/e: in the finished short; src: in the lecture. */
export interface Caption {
  s: number; e: number; src: Range; key: number; timed: boolean;
  words: { w: string; i: number | null; t: number; e: number; raw: string }[];  // t/e: the word in the lecture (t names it in edits)
  rows?: number[];  // words per line, where the render wraps this caption
}
/** The second caption line (a translation under the original). */
export interface SubCaption { s: number; e: number; src: Range; text: string }
export interface CaptionEdits { starts: number[]; joins: number[]; times: Record<string, Range> }

export interface Published { id: string; url: string; privacy: string; publish_at: number | null; at: number }

export interface Short extends ShortSettings {
  id: string;
  lecture_id: string;
  published?: { youtube?: Published };
  created: number;
  rendered: boolean;
  stale?: boolean;  // changed since it was rendered: the video doesn't show the changes
  job: Job | null;
  last_render?: { duration: number; cuts: number; hard_cuts: number; at: number };
  caption_edits?: CaptionEdits | null;  // this short's own caption splits, joins and timing
}

export interface Estimate {
  selected: number;
  duration: number;
  cuts: number;
  segments: Range[];
  fit: { target: number; min_gap: number; speed: number; final: number; fits: boolean; before: number } | null;
}

export interface Word {
  w: string; s: number; e: number; quran?: string; spoken?: string;
  ayah?: string;  // the ayah a Quran word is in ("الأعراف 7:134"), for the on-screen reference
  /** recognisers disagreed: "doubt" = no other model heard this word; "voted" = replaced by what two others heard */
  flag?: "doubt" | "voted" | "gemini";  // "gemini": changed by Gemini proofreading (reason in why)
  alts?: string[];  // what the other recognisers heard (or, for "voted"/"gemini", the original reading)
  why?: string;
  checked?: string;  // a doubtful word Gemini confirmed
  missing?: string;  // hadith words not heard after this one: offered to add
}
export interface Source {
  type: "quran" | "hadith";
  w0: number; w1: number;
  ref: string | null;      // "البقرة 2:93" / "Sahih al-Bukhari 755"
  url: string | null;
  grade?: string | null;
  text?: string | null;    // exact Quran text / the hadith's reference wording
  english?: string;
  cued?: boolean;
  places?: number;        // Quran words found in this many places (ref starts with "~": no surah/ayah claimed)
  keep_spoken?: boolean;  // Quran with the lecturer's own harakat (a reading he is discussing)
}
export interface Transcript {
  language: string;
  words: Word[];
  segments: { s: number; e: number; w0: number; w1: number; edited?: boolean }[];
  sources?: Source[];
  engine?: "whisper" | "tashkeel" | "tinyasr";  // tinyasr: accurate Arabic without a GPU, no harakat
  upgradable?: boolean;  // tinyasr's, and this computer has a GPU now
  proofread?: { model: string | null; changed: number; skipped?: number };
  retimed?: boolean;  // garbled stretches heard again for their word times  // set once Gemini has proofread it (skipped: parts it didn't answer)
  holes?: [number, number][];  // detected speech with no words (Whisper skipped it); seconds
}

export interface Translation {
  lang: string;
  source_lang: string;
  model: string;
  quran: string;  // published Quran translation used for whole verses
  segments: { text: string; source: string; edited?: boolean }[];  // per sentence; `source` = the text it was made from
}

export interface Camera {
  id: number;
  count: number;
  share: number;
  has_speaker: boolean;
  auto: { x: number; y: number; w: number } | null;
  manual: { x: number; y: number } | null;
  zoom?: number | null;
  added?: boolean;  // made by hand from a shot that was taken for another camera
}
export interface Cameras { status: "ready" | "analyzing"; has_lecturer?: boolean; cameras: Camera[]; job?: Job }

export interface Styles {
  presets: Record<string, { captions: TextStyle; title: TextStyle }>;
  custom: Record<string, StyleData>;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init);
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail ?? detail; } catch { /* not json */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return r.json() as Promise<T>;
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method, headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

export const defaultSettings = (name = "Short 1", style = "pill"): ShortSettings => ({
  name, ranges: [], title: null, style, style_data: null, min_gap: 0.4,
  transition: "morph", transition_frames: 4, zoom: 1, grade: false, captions: true, speed: 1, harakat: "all", quran_tag: true,
  even_volume: true,
});

export const api = {
  lectures: () => req<Lecture[]>("/api/lectures"),
  lecture: (id: string) => req<Lecture>(`/api/lectures/${id}`),
  importUrl: (url: string, language: string | null) => req<Lecture>("/api/lectures/url", json({ url, language })),
  importLocal: (path: string, language: string | null) => req<Lecture>("/api/lectures/local", json({ path, language })),
  importFile: (file: File, language: string | null) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("language", language ?? "");
    return req<Lecture>("/api/lectures/upload", { method: "POST", body: fd });
  },
  retryImport: (id: string) => req<Lecture>(`/api/lectures/${id}/retry`, { method: "POST" }),
  deleteLecture: (id: string, original = false) =>
    req<{ ok: boolean; freed: number }>(`/api/lectures/${id}${original ? "?original=true" : ""}`, { method: "DELETE" }),
  waveform: (id: string) => req<{ rate: number; peaks: number[] }>(`/api/lectures/${id}/waveform`),
  speech: (id: string) => req<Range[]>(`/api/lectures/${id}/speech`),
  transcript: (id: string) => req<Transcript>(`/api/lectures/${id}/transcript`),
  editSegment: (id: string, k: number, text: string | null) =>
    req<Transcript>(`/api/lectures/${id}/transcript/segments/${k}`, json({ text }, "PUT")),
  features: () => req<{ gemini: boolean; local_model: string | null; writer: boolean }>("/api/features"),
  proofread: (id: string) => req<Job>(`/api/lectures/${id}/proofread`, { method: "POST" }),
  retime: (id: string) => req<Job>(`/api/lectures/${id}/retime`, { method: "POST" }),
  fillHoles: (id: string) => req<Job>(`/api/lectures/${id}/transcript/fill`, { method: "POST" }),
  describeShort: (id: string, sid: string) => req<Short>(`/api/lectures/${id}/shorts/${sid}/describe`, { method: "POST" }),
  youtube: () => req<{ configured: boolean; connected: boolean; channel: string | null }>("/api/publish/youtube"),
  youtubeDisconnect: () => req<{ configured: boolean; connected: boolean; channel: string | null }>("/api/publish/youtube/disconnect", { method: "POST" }),
  publishYoutube: (id: string, sid: string, privacy: string, publish_at: number | null) =>
    req<Job>(`/api/lectures/${id}/shorts/${sid}/publish/youtube`, json({ privacy, publish_at })),
  moments: (id: string) => req<{ moments: Moment[] | null }>(`/api/lectures/${id}/moments`),
  suggestMoments: (id: string) => req<{ moments: Moment[] }>(`/api/lectures/${id}/moments`, { method: "POST" }),
  /** settle a doubtful word: another reading (may be several words, or "" to remove it), or null to keep it */
  missingWord: (id: string, i: number, add: boolean) =>
    req<Transcript>(`/api/lectures/${id}/transcript/words/${i}/missing`, json({ add })),
  editWord: (id: string, i: number, text: string | null) =>
    req<Transcript>(`/api/lectures/${id}/transcript/words/${i}`, json({ text }, "PUT")),
  translation: (id: string, lang: string) => req<Translation>(`/api/lectures/${id}/translation/${lang}`),
  editTranslation: (id: string, lang: string, k: number, text: string) =>
    req<Translation>(`/api/lectures/${id}/translation/${lang}/segments/${k}`, json({ text }, "PUT")),
  translate: (id: string, lang: string) => req<Job>(`/api/lectures/${id}/translate?lang=${lang}`, { method: "POST" }),
  transcribe: (id: string, engine = "tashkeel") => req<Job>(`/api/lectures/${id}/transcribe?engine=${engine}`, { method: "POST" }),
  estimate: (id: string, s: ShortSettings) => req<Estimate>(`/api/lectures/${id}/estimate`, json(s)),
  preview: async (id: string, body: object) => {
    const r = await fetch(`/api/lectures/${id}/preview`, json(body));
    if (!r.ok) throw new Error("preview failed");
    return URL.createObjectURL(await r.blob());
  },
  speaker: (id: string) => req<[number, number, number, number?, (number | null)?][]>(`/api/lectures/${id}/speaker`),
  cameras: (id: string) => req<Cameras>(`/api/lectures/${id}/cameras`),
  framingAt: (id: string, t: number) =>
    req<{ camera: number | null; mode: "manual" | "lecturer" | "camera" | "none"; x: number; y: number; zoom: number | null }>(
      `/api/lectures/${id}/framing-at?t=${t.toFixed(3)}`),
  setFramingAt: (id: string, t: number, x: number) => req<Camera>(`/api/lectures/${id}/framing-at`, json({ t, x }, "PUT")),
  addCamera: (id: string, t: number) => req<Camera>(`/api/lectures/${id}/cameras`, json({ t }, "POST")),
  setCameraZoom: (id: string, cid: number, zoom: number | null) =>
    req<Camera>(`/api/lectures/${id}/cameras/${cid}`, json({ zoom }, "PUT")),
  setFraming: (id: string, cid: number, manual: { x: number; y: number } | null) =>
    req<Camera>(`/api/lectures/${id}/cameras/${cid}`, json({ manual }, "PUT")),
  cameraThumb: (id: string, cid: number) => `/api/lectures/${id}/cameras/${cid}/thumb`,
  previewCut: async (id: string, s: ShortSettings, pause: Range) => {
    const r = await fetch(`/api/lectures/${id}/preview-cut`, json({ ...s, pause }));
    if (!r.ok) throw new Error("cut preview failed");
    return URL.createObjectURL(await r.blob());
  },
  shorts: (id: string) => req<Short[]>(`/api/lectures/${id}/shorts`),
  createShort: (id: string, s: ShortSettings) => req<Short>(`/api/lectures/${id}/shorts`, json(s)),
  /** `leaving`: the page may be closing, so the request is allowed to finish after it has gone */
  updateShort: (id: string, sid: string, s: ShortSettings, leaving = false) =>
    req<Short>(`/api/lectures/${id}/shorts/${sid}`, { ...json(s, "PUT"), keepalive: leaving }),
  captions: (id: string, sid: string, s: ShortSettings) =>
    req<{ captions: Caption[]; editable: boolean; sub?: SubCaption[] }>(`/api/lectures/${id}/shorts/${sid}/captions`, json(s)),
  setCaptionEdits: (id: string, sid: string, e: CaptionEdits) =>
    req<{ captions: Caption[]; editable: boolean; sub?: SubCaption[] }>(`/api/lectures/${id}/shorts/${sid}/captions`, json(e, "PUT")),
  /** replace the words i0..i1-1 (one caption) in the transcript */
  editWords: (id: string, i0: number, i1: number, text: string) =>
    req<Transcript>(`/api/lectures/${id}/transcript/words`, json({ i0, i1, text }, "PUT")),
  deleteShort: (id: string, sid: string) => req<{ ok: boolean }>(`/api/lectures/${id}/shorts/${sid}`, { method: "DELETE" }),
  render: (id: string, sid: string) => req<Job>(`/api/lectures/${id}/shorts/${sid}/render`, { method: "POST" }),
  jobs: (lectureId?: string) => req<Job[]>(`/api/jobs${lectureId ? `?lecture_id=${lectureId}` : ""}`),
  styles: () => req<Styles>("/api/styles"),
  saveStyle: (name: string, data: StyleData) => req<{ ok: boolean }>("/api/styles", json({ name, data })),
  videoUrl: (id: string) => `/api/lectures/${id}/video`,
  thumbUrl: (id: string) => `/api/lectures/${id}/thumb`,
  shortThumb: (id: string, sid: string, v?: number) => `/api/lectures/${id}/shorts/${sid}/thumb${v ? `?v=${v}` : ""}`,
  shortVideoUrl: (id: string, sid: string, v?: number) => `/api/lectures/${id}/shorts/${sid}/video${v ? `?v=${v}` : ""}`,
};
