import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export interface SceneItem {
  img: string;
  video?: string;
  vfxMode?: string;
  start: number;
  end: number;
}

export interface CaptionChunk {
  text: string;
  start: number;
  end: number;
  isClimax?: boolean;
}

export interface ScienceProps {
  durationSec: number;
  climaxStartSec: number;
  audioUrl: string;
  brandTag: string;
  pillarLabel: string;
  scenes: SceneItem[];
  captions: CaptionChunk[];
}

export const ScienceShort: React.FC<ScienceProps> = ({
  durationSec,
  climaxStartSec,
  audioUrl,
  brandTag,
  pillarLabel,
  scenes,
  captions,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const punchFrame = Math.round(fps * 3.0);
  const punchBump = interpolate(frame, [punchFrame - 5, punchFrame, punchFrame + 12], [0, 0.04, 0.0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const t = frame / fps;

  const isClimax = t >= climaxStartSec;

  // Zero-flash scene resolver
  let activeIdx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (t >= scenes[i].start) activeIdx = i;
  }
  const active = scenes[activeIdx] || { img: "art/scene_1.jpg", start: 0, end: durationSec };
  const localDur = Math.max(1, active.end - active.start);
  const elapsed = Math.max(0, t - active.start);
  const progress = Math.min(1, elapsed / localDur);

  const scale = activeIdx % 2 === 0 ? interpolate(progress, [0, 1], [1.02, 1.13]) : interpolate(progress, [0, 1], [1.13, 1.02]);
  const cutFade = activeIdx > 0 && elapsed < 0.24 ? interpolate(elapsed, [0, 0.24], [0.35, 1.0]) : 1.0;

  let currentCaption = "";
  let capElapsed = 0.2;
  if (captions.length > 0) {
    let cIdx = 0;
    for (let i = 0; i < captions.length; i++) {
      if (t >= captions[i].start) cIdx = i;
    }
    if (captions[cIdx]) {
      currentCaption = captions[cIdx].text;
      capElapsed = Math.max(0, t - captions[cIdx].start);
    }
  }
  const popScale = interpolate(Math.min(0.12, capElapsed), [0, 0.12], [0.94, 1.0]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#040814", fontFamily: "DejaVu Sans, sans-serif", overflow: "hidden" }}>
      <Audio src={staticFile(audioUrl)} />
      <AbsoluteFill style={{ opacity: cutFade }}>
        {active.video ? (
          scenes.map((sc, idx) => {
            if (!sc.video) return null;
            const fromF = Math.max(0, Math.round(sc.start * fps));
            const durF = Math.max(1, Math.round((sc.end - sc.start) * fps));
            return (
              <Sequence key={`ai-vid-${idx}`} from={fromF} durationInFrames={durF}>
                <OffthreadVideo
                  src={staticFile(sc.video)}
                  muted
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${1.02 + punchBump})`,
                    filter: "contrast(1.08) saturate(1.12)",
                  }}
                />
              </Sequence>
            );
          })
        ) : (
          <Img
            src={staticFile(active.img)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${scale + punchBump}) translate(${Math.sin(frame * 0.08) * 6}px, ${Math.cos(frame * 0.07) * 4}px)`,
              filter: "contrast(1.10) saturate(1.14)",
            }}
          />
        )}
      </AbsoluteFill>

      {/* Clean Deep-Space Cyan/Navy Vignette */}
      <AbsoluteFill
        style={{
          background: "linear-gradient(to bottom, rgba(4,10,24,0.62) 0%, rgba(4,10,24,0.06) 28%, rgba(4,10,24,0.12) 65%, rgba(4,10,24,0.88) 100%)",
        }}
      />

      {/* Top Science Pill Badge */}
      <div style={{ position: "absolute", top: 92, width: "100%", display: "flex", justifyContent: "center" }}>
        <div
          style={{
            padding: "10px 26px",
            borderRadius: 999,
            backgroundColor: "rgba(6, 18, 38, 0.78)",
            border: "1.5px solid rgba(56, 224, 255, 0.55)",
            color: "#7CEEFF",
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: 3,
            textTransform: "uppercase",
          }}
        >
          {pillarLabel} • {brandTag}
        </div>
      </div>

      {/* Live 4-Word Synced Captions */}
      <div
        style={{
          position: "absolute",
          bottom: 330,
          left: 52,
          right: 52,
          textAlign: "center",
          transform: `scale(${popScale})`,
          padding: "22px 28px",
          borderRadius: 20,
          backgroundColor: isClimax ? "rgba(6, 46, 76, 0.84)" : "rgba(5, 11, 24, 0.74)",
          border: isClimax ? "2px solid rgba(56, 224, 255, 0.85)" : "1px solid rgba(140, 225, 255, 0.25)",
          boxShadow: "0 14px 40px rgba(0,0,0,0.75)",
        }}
      >
        <div
          style={{
            color: isClimax ? "#9AF4FF" : "#FFFFFF",
            fontSize: 52,
            fontWeight: 900,
            lineHeight: 1.22,
            textShadow: "0 4px 16px rgba(0,0,0,0.92)",
          }}
        >
          {currentCaption}
        </div>
      </div>

      {/* Cyan Progress Bar */}
      <div style={{ position: "absolute", bottom: 0, left: 0, height: 8, width: `${Math.min(100, (t / Math.max(1, durationSec)) * 100)}%`, backgroundColor: "#22D3EE" }} />
    </AbsoluteFill>
  );
};
