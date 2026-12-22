import React, { useState } from 'react';
import {
  FileText, FolderOpen, Type, Scissors, Upload, Plus, Play, Download, Sparkles, RefreshCw,
} from 'lucide-react';
import { api } from '../api';

const ECOM_TEMPLATE = `[BGM: upbeat]
[HOOK] [AROLL] [SFX: riser] Stop scrolling if you're tired of wasting money on products that don't work!
[PROBLEM] Every single day I struggled with the exact same frustrating routine. [BROLL: problem | full | slideleft]
[DEMO] Then I tried this — watch how fast it works right out of the box. [BROLL: demo | pip | wipeleft] [SFX: whoosh]
[PROOF] Thousands of verified 5-star reviews say it paid for itself in the first week. [BROLL: proof | full | fade]
[CTA] Tap the link below right now before our bundle offer sells out! [SFX: cash_chime]`;

export default function LeftSidebar({
  project,
  presets,
  library,
  onUpdateProject,
  onUpload,
  onAnalyzeSilence,
  onTranscribe,
  onAddAssetAtPlayhead,
  onRescanLibrary,
  busyAction,
}) {
  const [tab, setTab] = useState('script');
  const [libFilter, setLibFilter] = useState('broll');
  const [search, setSearch] = useState('');

  const allBroll = [...(project?.uploaded_broll || []), ...(library?.broll || [])];
  const allSfx = [...(project?.uploaded_sfx || []), ...(library?.sfx || [])];
  const allMusic = [...(project?.uploaded_music || []), ...(library?.music || [])];

  const activeList = (
    libFilter === 'broll' ? allBroll : libFilter === 'sfx' ? allSfx : allMusic
  ).filter((item) => !search.trim() || item.name.toLowerCase().includes(search.toLowerCase()));

  const subPresets = presets?.subtitle_presets || {};
  const subStyle = project?.subtitle_style || {};

  const applySubtitlePreset = (presetKey) => {
    const p = subPresets[presetKey];
    if (!p) return;
    onUpdateProject({ subtitle_preset: presetKey, subtitle_style: { ...p } });
  };

  return (
    <div className="left-panel">
      <div className="tab-strip">
        <button className={`tab-btn ${tab === 'script' ? 'active' : ''}`} onClick={() => setTab('script')}>
          <FileText size={13} /> Script
        </button>
        <button className={`tab-btn ${tab === 'media' ? 'active' : ''}`} onClick={() => setTab('media')}>
          <FolderOpen size={13} /> Media
        </button>
        <button className={`tab-btn ${tab === 'subtitles' ? 'active' : ''}`} onClick={() => setTab('subtitles')}>
          <Type size={13} /> Captions
        </button>
        <button className={`tab-btn ${tab === 'silence' ? 'active' : ''}`} onClick={() => setTab('silence')}>
          <Scissors size={13} /> Silence
        </button>
      </div>

      <div className="panel-scroll">
        {tab === 'script' && (
          <>
            <div className="card">
              <div className="card-title">
                <span>Ad Format Mode</span>
              </div>
              <div className="pill-group">
                <button
                  className={`pill-btn ${project?.mode === 'ugc' ? 'active' : ''}`}
                  onClick={() => onUpdateProject({ mode: 'ugc' })}
                >
                  UGC Talking-Head
                </button>
                <button
                  className={`pill-btn ${project?.mode === 'sbv' ? 'active' : ''}`}
                  onClick={() => onUpdateProject({ mode: 'sbv' })}
                >
                  SBV Storyboard Ad
                </button>
              </div>
            </div>

            <div className="card">
              <div className="card-title">
                <span>E-Com Script & Beats</span>
                <button
                  className="btn btn-sm"
                  onClick={() => onUpdateProject({ script: ECOM_TEMPLATE })}
                >
                  <Sparkles size={11} /> Template
                </button>
              </div>
              <textarea
                className="textarea"
                rows={9}
                placeholder="Paste your UGC / SBV script here. Optional tags like [HOOK], [PROBLEM], [DEMO], [PROOF], [CTA] guide B-roll, transitions, and SFX..."
                value={project?.script || ''}
                onChange={(e) => onUpdateProject({ script: e.target.value })}
              />
              <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                AI matches spoken words + script beats to your B-roll library and adds transitions & SFX automatically.
              </div>
            </div>

            {project?.beats?.length > 0 && (
              <div className="card">
                <div className="card-title">Detected Storyboard Beats ({project.beats.length})</div>
                {project.beats.map((b) => (
                  <div key={b.id} className="asset-row" style={{ alignItems: 'flex-start', flexDirection: 'column', gap: 4 }}>
                    <span className={`beat-badge beat-${b.type}`}>{b.type}</span>
                    <span style={{ fontSize: 12, color: 'var(--text-main)' }}>{b.text}</span>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {tab === 'media' && (
          <>
            <div className="card">
              <div className="card-title">Project Uploads</div>
              <label className="btn btn-primary" style={{ justifyContent: 'center' }}>
                <Upload size={14} /> Upload Creator A-Roll Video
                <input
                  type="file"
                  accept="video/*"
                  hidden
                  onChange={(e) => e.target.files?.length && onUpload('aroll', e.target.files)}
                />
              </label>
              {project?.aroll_name && (
                <div style={{ fontSize: 11.5, color: 'var(--emerald)' }}>
                  Active A-Roll: {project.aroll_name} ({project.aroll_info?.duration || 0}s)
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 6 }}>
                <label className="btn btn-sm" style={{ justifyContent: 'center' }}>
                  + B-Roll
                  <input
                    type="file"
                    accept="video/*"
                    multiple
                    hidden
                    onChange={(e) => e.target.files?.length && onUpload('broll', e.target.files)}
                  />
                </label>
                <label className="btn btn-sm" style={{ justifyContent: 'center' }}>
                  + SFX
                  <input
                    type="file"
                    accept="audio/*"
                    multiple
                    hidden
                    onChange={(e) => e.target.files?.length && onUpload('sfx', e.target.files)}
                  />
                </label>
                <label className="btn btn-sm" style={{ justifyContent: 'center' }}>
                  + Music
                  <input
                    type="file"
                    accept="audio/*"
                    multiple
                    hidden
                    onChange={(e) => e.target.files?.length && onUpload('music', e.target.files)}
                  />
                </label>
              </div>
            </div>

            <div className="card">
              <div className="card-title">
                <span>Asset Library</span>
                <button className="btn btn-sm" onClick={onRescanLibrary} title="Rescan local asset folders">
                  <RefreshCw size={11} /> Rescan
                </button>
              </div>
              <div className="pill-group">
                <button className={`pill-btn ${libFilter === 'broll' ? 'active' : ''}`} onClick={() => setLibFilter('broll')}>
                  B-Roll ({allBroll.length})
                </button>
                <button className={`pill-btn ${libFilter === 'sfx' ? 'active' : ''}`} onClick={() => setLibFilter('sfx')}>
                  SFX ({allSfx.length})
                </button>
                <button className={`pill-btn ${libFilter === 'music' ? 'active' : ''}`} onClick={() => setLibFilter('music')}>
                  Music ({allMusic.length})
                </button>
              </div>
              <input
                className="input"
                placeholder={`Search ${libFilter}...`}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 320, overflowY: 'auto' }}>
                {activeList.length === 0 ? (
                  <div style={{ fontSize: 12, color: 'var(--text-dim)', padding: 8 }}>
                    No {libFilter} clips found. Upload above or add local folders in Settings.
                  </div>
                ) : (
                  activeList.slice(0, 60).map((item) => (
                    <div key={item.id} className="asset-row">
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600 }}>
                          {item.name}
                        </div>
                        <div style={{ fontSize: 10.5, color: 'var(--text-dim)' }}>
                          {item.duration ? `${item.duration.toFixed(1)}s` : ''} {item.tags?.slice(0, 3).join(' · ')}
                        </div>
                      </div>
                      <div style={{ display: 'flex', gap: 4 }}>
                        {libFilter !== 'broll' && (
                          <button
                            className="btn btn-sm btn-icon"
                            title="Preview audio"
                            onClick={() => new Audio(api.mediaUrl(item.path)).play().catch(() => {})}
                          >
                            <Play size={11} />
                          </button>
                        )}
                        <button
                          className="btn btn-sm"
                          onClick={() => onAddAssetAtPlayhead(libFilter, item)}
                        >
                          <Plus size={11} /> {libFilter === 'music' ? 'Use' : 'Add'}
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </>
        )}

        {tab === 'subtitles' && (
          <>
            <div className="card">
              <div className="card-title">
                <span>Subtitle Style</span>
                <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, textTransform: 'none' }}>
                  <input
                    type="checkbox"
                    checked={project?.burn_subtitles !== false}
                    onChange={(e) => onUpdateProject({ burn_subtitles: e.target.checked })}
                  />
                  Burn into MP4
                </label>
              </div>
              <select
                className="select"
                value={project?.subtitle_preset || 'hormozi_pop'}
                onChange={(e) => applySubtitlePreset(e.target.value)}
              >
                {Object.entries(subPresets).map(([k, p]) => (
                  <option key={k} value={k}>{p.name}</option>
                ))}
              </select>

              <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                Font Size: {subStyle.font_size || 68}px
              </label>
              <input
                type="range"
                min={36}
                max={96}
                value={subStyle.font_size || 68}
                onChange={(e) =>
                  onUpdateProject({ subtitle_style: { ...subStyle, font_size: Number(e.target.value) } })
                }
              />

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Active Word Color</span>
                <input
                  type="color"
                  value={subStyle.highlight_color || '#FFE600'}
                  onChange={(e) =>
                    onUpdateProject({ subtitle_style: { ...subStyle, highlight_color: e.target.value } })
                  }
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Position</span>
                <select
                  className="select"
                  value={subStyle.position || 'bottom_center'}
                  onChange={(e) =>
                    onUpdateProject({ subtitle_style: { ...subStyle, position: e.target.value } })
                  }
                >
                  <option value="bottom_center">Bottom Safe</option>
                  <option value="center_lower">Center-Lower (TikTok)</option>
                  <option value="center">Middle Center</option>
                  <option value="top_center">Top Safe</option>
                </select>
              </div>

              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
                <input
                  type="checkbox"
                  checked={Boolean(subStyle.uppercase)}
                  onChange={(e) =>
                    onUpdateProject({ subtitle_style: { ...subStyle, uppercase: e.target.checked } })
                  }
                />
                ALL CAPS Impact Style
              </label>
            </div>

            <div className="card">
              <div className="card-title">Export Caption Files</div>
              <div style={{ display: 'flex', gap: 6 }}>
                <a className="btn btn-sm" href={api.exportSubtitlesUrl(project?.id, 'srt')}>
                  <Download size={12} /> .SRT
                </a>
                <a className="btn btn-sm" href={api.exportSubtitlesUrl(project?.id, 'sbv')}>
                  <Download size={12} /> .SBV
                </a>
                <a className="btn btn-sm" href={api.exportSubtitlesUrl(project?.id, 'ass')}>
                  <Download size={12} /> .ASS
                </a>
              </div>
              {project?.transcript_engine && (
                <div style={{ fontSize: 11, color: 'var(--text-dim)' }}>
                  Engine: {project.transcript_engine} · {project.captions?.length || 0} cues
                </div>
              )}
            </div>
          </>
        )}

        {tab === 'silence' && (
          <div className="card">
            <div className="card-title">Silence Detection & Whisper</div>
            <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              Silence Threshold: {project?.silence_settings?.threshold_db ?? -32} dB
            </label>
            <input
              type="range"
              min={-48}
              max={-16}
              step={1}
              value={project?.silence_settings?.threshold_db ?? -32}
              onChange={(e) =>
                onUpdateProject({
                  silence_settings: { ...project.silence_settings, threshold_db: Number(e.target.value) },
                })
              }
            />

            <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              Min Silence Gap: {(project?.silence_settings?.min_silence_duration ?? 0.35).toFixed(2)}s
            </label>
            <input
              type="range"
              min={0.15}
              max={1.2}
              step={0.05}
              value={project?.silence_settings?.min_silence_duration ?? 0.35}
              onChange={(e) =>
                onUpdateProject({
                  silence_settings: { ...project.silence_settings, min_silence_duration: Number(e.target.value) },
                })
              }
            />

            <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              Speech Padding: {(project?.silence_settings?.padding ?? 0.09).toFixed(2)}s
            </label>
            <input
              type="range"
              min={0.02}
              max={0.25}
              step={0.01}
              value={project?.silence_settings?.padding ?? 0.09}
              onChange={(e) =>
                onUpdateProject({
                  silence_settings: { ...project.silence_settings, padding: Number(e.target.value) },
                })
              }
            />

            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={project?.silence_settings?.voice_band_filter !== false}
                onChange={(e) =>
                  onUpdateProject({
                    silence_settings: { ...project.silence_settings, voice_band_filter: e.target.checked },
                  })
                }
              />
              Voice-band bandpass filter (ignores room hum)
            </label>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 6 }}>
              <button
                className="btn"
                disabled={!project?.aroll_path || Boolean(busyAction)}
                onClick={onAnalyzeSilence}
              >
                <Scissors size={14} /> Re-Cut Silence Only
              </button>
              <button
                className="btn"
                disabled={!project?.aroll_path || Boolean(busyAction)}
                onClick={onTranscribe}
              >
                <Type size={14} /> Re-Transcribe Captions (Whisper)
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
