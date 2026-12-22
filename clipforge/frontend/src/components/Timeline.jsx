import React, { useRef, useState } from 'react';
import { Film, Mic, Type, Volume2, Music, ZoomIn, ZoomOut, Plus } from 'lucide-react';

export default function Timeline({
  project,
  playhead,
  setPlayhead,
  selectedItem,
  setSelectedItem,
  onToggleSegment,
  onAddBrollAtPlayhead,
}) {
  const [pxPerSec, setPxPerSec] = useState(56);
  const canvasRef = useRef(null);

  const duration = Math.max(8, Number(project?.edited_duration || project?.aroll_info?.duration || 12));
  const widthPx = Math.max(700, Math.ceil((duration + 1.5) * pxPerSec));

  const handleRulerClick = (e) => {
    if (!canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.max(0, e.clientX - rect.left);
    const t = Math.min(duration, Math.max(0, x / pxPerSec));
    setPlayhead(Number(t.toFixed(2)));
  };

  const ticks = [];
  const step = pxPerSec >= 60 ? 1 : 2;
  for (let s = 0; s <= Math.ceil(duration); s += step) {
    ticks.push(s);
  }

  return (
    <div className="timeline-dock">
      <div className="timeline-toolbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <strong style={{ fontSize: 12 }}>Timeline</strong>
          <span style={{ color: 'var(--text-muted)', fontSize: 11.5 }}>
            {project?.segments?.filter((s) => s.enabled !== false).length || 0} kept cuts
            {project?.silences?.length ? ` · ${project.silences.length} silences cut` : ''}
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <button
            className="btn btn-sm"
            onClick={onAddBrollAtPlayhead}
            disabled={!project?.aroll_path}
            title="Insert B-roll clip at current playhead"
          >
            <Plus size={12} /> B-Roll at {playhead.toFixed(1)}s
          </button>
          <button className="btn btn-sm btn-icon" onClick={() => setPxPerSec((p) => Math.max(24, p - 12))}>
            <ZoomOut size={13} />
          </button>
          <button className="btn btn-sm btn-icon" onClick={() => setPxPerSec((p) => Math.min(130, p + 12))}>
            <ZoomIn size={13} />
          </button>
        </div>
      </div>

      <div className="timeline-scroll">
        {/* Track Headers */}
        <div className="track-headers">
          <div className="ruler-header-cell">Timecode</div>
          <div className="track-header-cell" style={{ color: '#22d3ee' }}>
            <Film size={13} /> V2 · B-Roll
          </div>
          <div className="track-header-cell" style={{ color: '#818cf8' }}>
            <Mic size={13} /> V1 · A-Roll Cuts
          </div>
          <div className="track-header-cell" style={{ color: '#fbbf24' }}>
            <Type size={13} /> T1 · Subtitles
          </div>
          <div className="track-header-cell" style={{ color: '#f472b6' }}>
            <Volume2 size={13} /> A2 · SFX
          </div>
          <div className="track-header-cell" style={{ color: '#34d399' }}>
            <Music size={13} /> A3 · BGM
          </div>
        </div>

        {/* Tracks Canvas */}
        <div className="tracks-canvas" ref={canvasRef} style={{ minWidth: widthPx }}>
          {/* Time Ruler */}
          <div className="time-ruler" onClick={handleRulerClick}>
            {ticks.map((sec) => (
              <div
                key={sec}
                style={{
                  position: 'absolute',
                  left: sec * pxPerSec,
                  top: 0,
                  bottom: 0,
                  borderLeft: '1px solid #2b3852',
                  paddingLeft: 4,
                  fontSize: 10,
                  color: 'var(--text-dim)',
                  lineHeight: '22px',
                  pointerEvents: 'none',
                }}
              >
                {sec}s
              </div>
            ))}
          </div>

          {/* V2: B-Roll */}
          <div className="track-lane" onClick={handleRulerClick}>
            {(project?.broll_track || []).map((b) => {
              const left = b.start * pxPerSec;
              const w = Math.max(28, (b.end - b.start) * pxPerSec);
              const isSel = selectedItem?.type === 'broll' && selectedItem?.id === b.id;
              return (
                <div
                  key={b.id}
                  className={`clip-block clip-broll ${isSel ? 'selected' : ''}`}
                  style={{ left, width: w }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedItem({ type: 'broll', id: b.id });
                    setPlayhead(b.start);
                  }}
                  title={`${b.name} (${b.transition})`}
                >
                  <span>{b.name}</span>
                  <span style={{ opacity: 0.75, fontSize: 10 }}>[{b.transition}]</span>
                </div>
              );
            })}
          </div>

          {/* V1: A-Roll kept speech segments */}
          <div className="track-lane" onClick={handleRulerClick}>
            {(project?.segments || []).map((seg, idx) => {
              const enabled = seg.enabled !== false;
              const left = enabled
                ? (seg.timeline_start || 0) * pxPerSec
                : idx * 36;
              const w = enabled ? Math.max(24, seg.duration * pxPerSec) : 28;
              if (!enabled) return null;
              const isSel = selectedItem?.type === 'segment' && selectedItem?.id === seg.id;
              return (
                <div
                  key={seg.id}
                  className={`clip-block clip-aroll ${isSel ? 'selected' : ''}`}
                  style={{ left, width: w }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedItem({ type: 'segment', id: seg.id });
                    setPlayhead(seg.timeline_start || 0);
                  }}
                  onDoubleClick={() => onToggleSegment(seg.id)}
                  title={`Speech #${idx + 1} (${seg.source_start.toFixed(1)}s-${seg.source_end.toFixed(1)}s) · Double-click to toggle`}
                >
                  #{idx + 1} ({seg.duration.toFixed(1)}s)
                </div>
              );
            })}
          </div>

          {/* T1: Subtitles */}
          <div className="track-lane" onClick={handleRulerClick}>
            {(project?.captions || []).map((cap) => {
              const left = cap.start * pxPerSec;
              const w = Math.max(24, (cap.end - cap.start) * pxPerSec);
              const isSel = selectedItem?.type === 'caption' && selectedItem?.id === cap.id;
              return (
                <div
                  key={cap.id}
                  className={`clip-block clip-caption ${isSel ? 'selected' : ''}`}
                  style={{ left, width: w }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedItem({ type: 'caption', id: cap.id });
                    setPlayhead(cap.start);
                  }}
                  title={cap.text}
                >
                  {cap.text}
                </div>
              );
            })}
          </div>

          {/* A2: SFX */}
          <div className="track-lane" onClick={handleRulerClick}>
            {(project?.sfx_track || []).map((sfx) => {
              const left = sfx.time * pxPerSec;
              const isSel = selectedItem?.type === 'sfx' && selectedItem?.id === sfx.id;
              return (
                <div
                  key={sfx.id}
                  className={`clip-block clip-sfx ${isSel ? 'selected' : ''}`}
                  style={{ left, width: Math.max(66, 0.8 * pxPerSec) }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedItem({ type: 'sfx', id: sfx.id });
                    setPlayhead(sfx.time);
                  }}
                  title={`${sfx.name} @ ${sfx.time}s`}
                >
                  {sfx.name}
                </div>
              );
            })}
          </div>

          {/* A3: BGM */}
          <div className="track-lane" onClick={handleRulerClick}>
            {project?.bgm?.enabled && project?.bgm?.path && (
              <div
                className={`clip-block clip-bgm ${
                  selectedItem?.type === 'bgm' ? 'selected' : ''
                }`}
                style={{ left: 0, width: Math.max(120, (project.edited_duration || duration) * pxPerSec) }}
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedItem({ type: 'bgm', id: 'bgm' });
                }}
              >
                <span>
                  {project.bgm.name} · Vol {Math.round((project.bgm.volume || 0.24) * 100)}%
                  {project.bgm.ducking !== false ? ' (Auto-Ducked)' : ''}
                </span>
              </div>
            )}
          </div>

          {/* Playhead */}
          <div className="playhead-line" style={{ left: playhead * pxPerSec }}>
            <div className="playhead-head" />
          </div>
        </div>
      </div>
    </div>
  );
}
