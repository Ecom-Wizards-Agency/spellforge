import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Play, Pause, SkipBack, Volume2, VolumeX, Film, Sparkles } from 'lucide-react';
import { api } from '../api';

function formatTime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const mins = Math.floor(s / 60);
  const rem = (s % 60).toFixed(1).padStart(4, '0');
  return `${mins}:${rem}`;
}

export default function VideoPreview({
  project,
  playhead,
  setPlayhead,
  isPlaying,
  setIsPlaying,
  previewRendered,
  setPreviewRendered,
}) {
  const arollVideoRef = useRef(null);
  const brollVideoRef = useRef(null);
  const bgmAudioRef = useRef(null);
  const renderedVideoRef = useRef(null);
  const firedSfxRef = useRef(new Set());
  const lastFrameRef = useRef(null);
  const [muted, setMuted] = useState(false);

  const enabledSegments = useMemo(
    () => (project?.segments || []).filter((s) => s.enabled !== false),
    [project?.segments]
  );

  const totalDuration = useMemo(() => {
    if (project?.edited_duration > 0) return project.edited_duration;
    if (enabledSegments.length > 0) {
      return enabledSegments[enabledSegments.length - 1].timeline_end || 0;
    }
    return project?.aroll_info?.duration || 0;
  }, [project, enabledSegments]);

  const activeBroll = useMemo(() => {
    return (project?.broll_track || []).find(
      (b) => playhead >= b.start && playhead <= b.end
    );
  }, [project?.broll_track, playhead]);

  const activeCaption = useMemo(() => {
    return (project?.captions || []).find(
      (c) => playhead >= c.start && playhead <= c.end
    );
  }, [project?.captions, playhead]);

  // Map timeline playhead -> original A-roll source timestamp
  const mapTimelineToSource = (t) => {
    for (const seg of enabledSegments) {
      if (t >= seg.timeline_start && t <= seg.timeline_end) {
        return seg.source_start + (t - seg.timeline_start);
      }
    }
    return enabledSegments[0]?.source_start || 0;
  };

  // Master playback loop using requestAnimationFrame in Timeline Preview mode
  useEffect(() => {
    if (previewRendered || !isPlaying || totalDuration <= 0) {
      lastFrameRef.current = null;
      return;
    }

    let rafId;
    const tick = (now) => {
      if (lastFrameRef.current == null) {
        lastFrameRef.current = now;
      }
      const dt = Math.min(0.1, (now - lastFrameRef.current) / 1000);
      lastFrameRef.current = now;

      setPlayhead((prev) => {
        const next = prev + dt;
        // Fire SFX cues crossed in [prev, next]
        if (!muted) {
          for (const sfx of project?.sfx_track || []) {
            if (sfx.time >= prev && sfx.time <= next && !firedSfxRef.current.has(sfx.id)) {
              firedSfxRef.current.add(sfx.id);
              const audio = new Audio(api.mediaUrl(sfx.path));
              audio.volume = Math.min(1, sfx.volume ?? 0.5);
              audio.play().catch(() => {});
            }
          }
        }
        if (next >= totalDuration) {
          setIsPlaying(false);
          firedSfxRef.current.clear();
          return 0;
        }
        return next;
      });
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, previewRendered, totalDuration, muted, project?.sfx_track, setPlayhead, setIsPlaying]);

  // Keep A-roll HTML5 video element synced to mapped source time
  useEffect(() => {
    if (previewRendered) return;
    const vid = arollVideoRef.current;
    if (!vid || !project?.aroll_path) return;
    const srcTime = mapTimelineToSource(playhead);
    if (Math.abs(vid.currentTime - srcTime) > 0.22) {
      vid.currentTime = srcTime;
    }
    if (isPlaying) {
      vid.muted = muted;
      if (vid.paused) vid.play().catch(() => {});
    } else if (!vid.paused) {
      vid.pause();
    }
  }, [playhead, isPlaying, previewRendered, muted, project?.aroll_path, enabledSegments]);

  // Keep active B-roll video element synced
  useEffect(() => {
    if (previewRendered) return;
    const vid = brollVideoRef.current;
    if (!vid || !activeBroll) return;
    const localTime = Math.max(0, playhead - activeBroll.start + (activeBroll.clip_offset || 0));
    if (Math.abs(vid.currentTime - localTime) > 0.25) {
      vid.currentTime = localTime;
    }
    if (isPlaying && vid.paused) {
      vid.play().catch(() => {});
    } else if (!isPlaying && !vid.paused) {
      vid.pause();
    }
  }, [activeBroll, playhead, isPlaying, previewRendered]);

  // Keep BGM audio synced with simulated ducking
  useEffect(() => {
    const aud = bgmAudioRef.current;
    if (!aud || previewRendered || !project?.bgm?.enabled || !project?.bgm?.path) return;
    const baseVol = project.bgm.volume ?? 0.24;
    const isSpeaking = Boolean(activeCaption) && project.bgm.ducking !== false;
    aud.volume = muted ? 0 : isSpeaking ? baseVol * 0.42 : baseVol;
    if (isPlaying && aud.paused) {
      aud.play().catch(() => {});
    } else if (!isPlaying && !aud.paused) {
      aud.pause();
    }
  }, [isPlaying, muted, previewRendered, activeCaption, project?.bgm]);

  const arKey = project?.aspect_ratio || '9:16';
  const aspectCss =
    arKey === '9:16'
      ? '9 / 16'
      : arKey === '4:5'
      ? '4 / 5'
      : arKey === '1:1'
      ? '1 / 1'
      : '16 / 9';

  const subStyle = project?.subtitle_style || {};
  const subPos = subStyle.position || 'bottom_center';
  const subBottom = subPos === 'center_lower' ? '22%' : subPos === 'center' ? '45%' : '13%';
  const subTop = subPos === 'top_center' ? '12%' : 'auto';
  const fontScale = arKey === '16:9' ? 0.34 : 0.31;

  const hasRender = Boolean(project?.last_render?.output_path);

  return (
    <div className="center-stage">
      <div className="preview-area">
        {!project?.aroll_path ? (
          <div style={{ textAlign: 'center', maxWidth: 400, color: 'var(--text-muted)' }}>
            <Film size={46} style={{ opacity: 0.45, marginBottom: 12 }} />
            <h3 style={{ margin: '0 0 8px', color: 'var(--text-main)' }}>
              Upload Creator A-Roll or Load Demo
            </h3>
            <p style={{ fontSize: 13, lineHeight: 1.5, margin: 0 }}>
              Upload a talking-head video in the Media tab or click <strong>Load Demo UGC Ad</strong> in the top bar to test silence cutting, Whisper subtitles, script-matched B-roll, SFX, and ducked BGM.
            </p>
          </div>
        ) : previewRendered && hasRender ? (
          <div className="video-frame" style={{ aspectRatio: aspectCss, height: '100%' }}>
            <video
              ref={renderedVideoRef}
              className="video-layer"
              src={`${api.downloadRenderUrl(project.id)}?t=${project.last_render.rendered_at || 1}`}
              controls
              autoPlay
            />
          </div>
        ) : (
          <div className="video-frame" style={{ aspectRatio: aspectCss, height: '100%' }}>
            <video
              ref={arollVideoRef}
              className="video-layer"
              src={api.mediaUrl(project.aroll_path)}
              playsInline
            />

            {activeBroll && (
              <video
                key={activeBroll.id}
                ref={brollVideoRef}
                className={activeBroll.layout === 'pip_top' ? 'broll-pip' : 'video-layer'}
                style={
                  activeBroll.layout === 'pip_top'
                    ? undefined
                    : { position: 'absolute', inset: 0, zIndex: 3 }
                }
                src={api.mediaUrl(activeBroll.path)}
                muted
                loop
                playsInline
              />
            )}

            {project?.burn_subtitles !== false && activeCaption && (
              <div
                className="subtitle-overlay"
                style={{
                  bottom: subTop === 'auto' ? subBottom : 'auto',
                  top: subTop,
                  fontFamily: subStyle.font || 'Arial Black, sans-serif',
                  fontSize: Math.max(15, Math.round((subStyle.font_size || 68) * fontScale)),
                  fontWeight: subStyle.bold !== false ? 900 : 600,
                  textTransform: subStyle.uppercase ? 'uppercase' : 'none',
                  textShadow: `0 2px 10px ${subStyle.outline_color || '#000'}, 0 0 4px ${subStyle.outline_color || '#000'}`,
                }}
              >
                <span
                  style={{
                    display: 'inline-block',
                    padding: (subStyle.bg_opacity || 0) > 0.05 ? '4px 12px' : '0',
                    borderRadius: 8,
                    backgroundColor:
                      (subStyle.bg_opacity || 0) > 0.05
                        ? `rgba(15, 23, 42, ${subStyle.bg_opacity})`
                        : 'transparent',
                  }}
                >
                  {(activeCaption.words && activeCaption.words.length > 0
                    ? activeCaption.words
                    : [{ word: activeCaption.text, start: activeCaption.start, end: activeCaption.end }]
                  ).map((w, idx) => {
                    const isWordActive = playhead >= w.start && playhead <= w.end + 0.06;
                    return (
                      <span
                        key={idx}
                        style={{
                          color: isWordActive
                            ? subStyle.highlight_color || '#FFE600'
                            : subStyle.primary_color || '#FFFFFF',
                          transform: isWordActive ? 'scale(1.06)' : 'scale(1)',
                          display: 'inline-block',
                          margin: '0 3px',
                          transition: 'transform 0.08s ease',
                        }}
                      >
                        {w.word}
                      </span>
                    );
                  })}
                </span>
              </div>
            )}

            {project?.bgm?.enabled && project?.bgm?.path && (
              <audio ref={bgmAudioRef} src={api.mediaUrl(project.bgm.path)} loop />
            )}
          </div>
        )}
      </div>

      {/* Transport Bar */}
      <div className="transport-bar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <button
            className="btn btn-sm btn-icon"
            title="Jump to start"
            onClick={() => {
              firedSfxRef.current.clear();
              setPlayhead(0);
            }}
          >
            <SkipBack size={14} />
          </button>
          <button
            className="btn btn-primary btn-sm"
            disabled={!project?.aroll_path}
            onClick={() => {
              if (!isPlaying && playhead >= totalDuration - 0.05) {
                firedSfxRef.current.clear();
                setPlayhead(0);
              }
              setIsPlaying((p) => !p);
            }}
          >
            {isPlaying ? <Pause size={14} /> : <Play size={14} />}
            {isPlaying ? 'Pause' : 'Play'}
          </button>
          <button
            className="btn btn-sm btn-icon"
            title={muted ? 'Unmute preview' : 'Mute preview'}
            onClick={() => setMuted((m) => !m)}
          >
            {muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
          </button>
          <span style={{ fontSize: 12, fontVariantNumeric: 'tabular-nums', color: 'var(--text-muted)' }}>
            {formatTime(playhead)} / {formatTime(totalDuration)}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {activeBroll && !previewRendered && (
            <span style={{ fontSize: 11.5, color: 'var(--cyan)', fontWeight: 600 }}>
              B-Roll: {activeBroll.name}
            </span>
          )}
          {hasRender && (
            <button
              className={`btn btn-sm ${previewRendered ? 'btn-emerald' : ''}`}
              onClick={() => {
                setIsPlaying(false);
                setPreviewRendered((v) => !v);
              }}
            >
              <Sparkles size={13} />
              {previewRendered ? 'Back to Live Editor' : 'Preview Exported MP4'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
