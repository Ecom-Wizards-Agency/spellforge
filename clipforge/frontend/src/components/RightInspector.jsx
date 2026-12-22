import React from 'react';
import { Trash2, Play, Sliders } from 'lucide-react';
import { api } from '../api';

export default function RightInspector({
  project,
  presets,
  library,
  selectedItem,
  onUpdateProject,
  onToggleSegment,
}) {
  const transitions = presets?.transitions || [];
  const allBroll = [...(project?.uploaded_broll || []), ...(library?.broll || [])];
  const allSfx = [...(project?.uploaded_sfx || []), ...(library?.sfx || [])];
  const allMusic = [...(project?.uploaded_music || []), ...(library?.music || [])];

  const renderContent = () => {
    if (!selectedItem) {
      return (
        <div className="card">
          <div className="card-title">Inspector</div>
          <p style={{ fontSize: 12.5, color: 'var(--text-muted)', margin: 0, lineHeight: 1.5 }}>
            Click any <strong>B-Roll</strong>, <strong>A-Roll cut</strong>, <strong>Caption</strong>, <strong>SFX</strong>, or <strong>BGM</strong> clip in the timeline below to customize timings, transitions, layouts, and audio levels.
          </p>
        </div>
      );
    }

    if (selectedItem.type === 'broll') {
      const clip = (project?.broll_track || []).find((b) => b.id === selectedItem.id);
      if (!clip) return null;
      const updateClip = (patch) => {
        const next = (project.broll_track || []).map((b) => (b.id === clip.id ? { ...b, ...patch } : b));
        onUpdateProject({ broll_track: next });
      };
      return (
        <div className="card">
          <div className="card-title">
            <span>B-Roll Inspector</span>
            <button
              className="btn btn-sm"
              style={{ color: 'var(--danger)' }}
              onClick={() =>
                onUpdateProject({
                  broll_track: (project.broll_track || []).filter((b) => b.id !== clip.id),
                })
              }
            >
              <Trash2 size={12} />
            </button>
          </div>
          <div style={{ fontSize: 12, fontWeight: 600 }}>{clip.name}</div>
          {clip.reason && <div style={{ fontSize: 11, color: 'var(--cyan)' }}>{clip.reason}</div>}

          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>Swap B-Roll Clip</label>
          <select
            className="select"
            value={clip.asset_id}
            onChange={(e) => {
              const found = allBroll.find((b) => b.id === e.target.value);
              if (found) updateClip({ asset_id: found.id, name: found.name, path: found.path });
            }}
          >
            {allBroll.map((b) => (
              <option key={b.id} value={b.id}>{b.name}</option>
            ))}
          </select>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Start (s)</label>
              <input
                className="input"
                type="number"
                step="0.1"
                style={{ width: '100%' }}
                value={clip.start}
                onChange={(e) => updateClip({ start: Math.max(0, Number(e.target.value)) })}
              />
            </div>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>End (s)</label>
              <input
                className="input"
                type="number"
                step="0.1"
                style={{ width: '100%' }}
                value={clip.end}
                onChange={(e) => updateClip({ end: Math.max(clip.start + 0.4, Number(e.target.value)) })}
              />
            </div>
          </div>

          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>Layout</label>
          <select
            className="select"
            value={clip.layout || 'full'}
            onChange={(e) => updateClip({ layout: e.target.value })}
          >
            <option value="full">Full-Screen Cutaway</option>
            <option value="pip_top">PIP Overlay (Creator Behind)</option>
          </select>

          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>Transition In</label>
          <select
            className="select"
            value={clip.transition || 'slideleft'}
            onChange={(e) => updateClip({ transition: e.target.value })}
          >
            {transitions.map((t) => (
              <option key={t.id} value={t.id}>{t.label}</option>
            ))}
          </select>
        </div>
      );
    }

    if (selectedItem.type === 'caption') {
      const cap = (project?.captions || []).find((c) => c.id === selectedItem.id);
      if (!cap) return null;
      const updateCap = (patch) => {
        const next = (project.captions || []).map((c) => (c.id === cap.id ? { ...c, ...patch } : c));
        onUpdateProject({ captions: next });
      };
      return (
        <div className="card">
          <div className="card-title">Caption Cue</div>
          <textarea
            className="textarea"
            rows={3}
            value={cap.text}
            onChange={(e) => {
              const txt = e.target.value;
              const toks = txt.trim().split(/\s+/).filter(Boolean);
              const dur = Math.max(0.2, cap.end - cap.start);
              const step = dur / Math.max(1, toks.length);
              const words = toks.map((w, i) => ({
                word: w,
                start: Number((cap.start + i * step).toFixed(3)),
                end: Number((cap.start + (i + 1) * step).toFixed(3)),
              }));
              updateCap({ text: txt, words });
            }}
          />
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>Start (s)</label>
              <input
                className="input"
                type="number"
                step="0.05"
                style={{ width: '100%' }}
                value={cap.start}
                onChange={(e) => updateCap({ start: Math.max(0, Number(e.target.value)) })}
              />
            </div>
            <div>
              <label style={{ fontSize: 11, color: 'var(--text-muted)' }}>End (s)</label>
              <input
                className="input"
                type="number"
                step="0.05"
                style={{ width: '100%' }}
                value={cap.end}
                onChange={(e) => updateCap({ end: Math.max(cap.start + 0.1, Number(e.target.value)) })}
              />
            </div>
          </div>
        </div>
      );
    }

    if (selectedItem.type === 'sfx') {
      const sfx = (project?.sfx_track || []).find((s) => s.id === selectedItem.id);
      if (!sfx) return null;
      const updateSfx = (patch) => {
        const next = (project.sfx_track || []).map((s) => (s.id === sfx.id ? { ...s, ...patch } : s));
        onUpdateProject({ sfx_track: next });
      };
      return (
        <div className="card">
          <div className="card-title">
            <span>SFX Cue</span>
            <button
              className="btn btn-sm"
              style={{ color: 'var(--danger)' }}
              onClick={() =>
                onUpdateProject({
                  sfx_track: (project.sfx_track || []).filter((s) => s.id !== sfx.id),
                })
              }
            >
              <Trash2 size={12} />
            </button>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <select
              className="select"
              style={{ flex: 1 }}
              value={sfx.asset_id}
              onChange={(e) => {
                const found = allSfx.find((s) => s.id === e.target.value);
                if (found) updateSfx({ asset_id: found.id, name: found.name, path: found.path });
              }}
            >
              {allSfx.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <button
              className="btn btn-sm btn-icon"
              onClick={() => new Audio(api.mediaUrl(sfx.path)).play().catch(() => {})}
            >
              <Play size={12} />
            </button>
          </div>
          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>Trigger Time (s)</label>
          <input
            className="input"
            type="number"
            step="0.05"
            value={sfx.time}
            onChange={(e) => updateSfx({ time: Math.max(0, Number(e.target.value)) })}
          />
          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            Volume: {Math.round((sfx.volume ?? 0.5) * 100)}%
          </label>
          <input
            type="range"
            min={0.05}
            max={1.2}
            step={0.05}
            value={sfx.volume ?? 0.5}
            onChange={(e) => updateSfx({ volume: Number(e.target.value) })}
          />
        </div>
      );
    }

    if (selectedItem.type === 'bgm') {
      const bgm = project?.bgm || {};
      const updateBgm = (patch) => onUpdateProject({ bgm: { ...bgm, ...patch } });
      return (
        <div className="card">
          <div className="card-title">Background Music</div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
            <input
              type="checkbox"
              checked={Boolean(bgm.enabled)}
              onChange={(e) => updateBgm({ enabled: e.target.checked })}
            />
            Enable Background Music
          </label>
          <select
            className="select"
            value={bgm.asset_id || ''}
            onChange={(e) => {
              const found = allMusic.find((m) => m.id === e.target.value);
              if (found) updateBgm({ asset_id: found.id, name: found.name, path: found.path, enabled: true });
            }}
          >
            {allMusic.map((m) => (
              <option key={m.id} value={m.id}>{m.name}</option>
            ))}
          </select>
          <label style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
            Music Volume: {Math.round((bgm.volume ?? 0.24) * 100)}%
          </label>
          <input
            type="range"
            min={0.02}
            max={0.8}
            step={0.02}
            value={bgm.volume ?? 0.24}
            onChange={(e) => updateBgm({ volume: Number(e.target.value) })}
          />
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
            <input
              type="checkbox"
              checked={bgm.ducking !== false}
              onChange={(e) => updateBgm({ ducking: e.target.checked })}
            />
            Auto-Duck Music Under Voice
          </label>
        </div>
      );
    }

    if (selectedItem.type === 'segment') {
      const seg = (project?.segments || []).find((s) => s.id === selectedItem.id);
      if (!seg) return null;
      return (
        <div className="card">
          <div className="card-title">A-Roll Speech Cut</div>
          <div style={{ fontSize: 12 }}>
            Source: {seg.source_start.toFixed(2)}s → {seg.source_end.toFixed(2)}s ({seg.duration.toFixed(2)}s)
          </div>
          <button className="btn btn-sm" onClick={() => onToggleSegment(seg.id)}>
            {seg.enabled !== false ? 'Exclude Segment' : 'Restore Segment'}
          </button>
        </div>
      );
    }

    return null;
  };

  return (
    <div className="right-panel">
      <div className="panel-scroll">
        {renderContent()}

        <div className="card">
          <div className="card-title">
            <span><Sliders size={12} style={{ verticalAlign: 'middle' }} /> Project Stats</span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', flexDirection: 'column', gap: 5 }}>
            <div>Original A-Roll: {project?.aroll_info?.duration ? `${project.aroll_info.duration.toFixed(1)}s` : '—'}</div>
            <div>Edited Length: {project?.edited_duration ? `${project.edited_duration.toFixed(1)}s` : '—'}</div>
            <div>B-Roll Cutaways: {project?.broll_track?.length || 0}</div>
            <div>SFX Cues: {project?.sfx_track?.length || 0}</div>
            <div>Captions: {project?.captions?.length || 0}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
