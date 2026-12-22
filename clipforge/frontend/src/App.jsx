import React, { useEffect, useRef, useState } from 'react';
import {
  Wand2, Download, Settings, Plus, Sparkles, Film, Loader2,
} from 'lucide-react';
import { api } from './api';
import LeftSidebar from './components/LeftSidebar';
import VideoPreview from './components/VideoPreview';
import RightInspector from './components/RightInspector';
import Timeline from './components/Timeline';
import SettingsModal from './components/SettingsModal';

export default function App() {
  const [projectsList, setProjectsList] = useState([]);
  const [project, setProject] = useState(null);
  const [presets, setPresets] = useState(null);
  const [library, setLibrary] = useState({ broll: [], sfx: [], music: [] });
  const [settings, setSettings] = useState(null);
  const [showSettings, setShowSettings] = useState(false);

  const [playhead, setPlayhead] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [selectedItem, setSelectedItem] = useState(null);
  const [previewRendered, setPreviewRendered] = useState(false);

  const [busyAction, setBusyAction] = useState('');
  const [renderJob, setRenderJob] = useState({ status: 'idle', progress: 0, message: '' });
  const [toast, setToast] = useState('');
  const saveTimerRef = useRef(null);

  const notify = (msg) => {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? '' : cur)), 3600);
  };

  useEffect(() => {
    async function bootstrap() {
      try {
        const [pRes, libRes, setRes, listRes] = await Promise.all([
          api.getPresets(),
          api.getLibrary(),
          api.getSettings(),
          api.listProjects(),
        ]);
        setPresets(pRes);
        setLibrary(libRes);
        setSettings(setRes);
        const list = listRes.projects || [];
        setProjectsList(list);
        if (list.length > 0) {
          const loaded = await api.getProject(list[0].id);
          setProject(loaded);
        } else {
          const created = await api.createProject({ name: 'My First UGC Ad', mode: 'ugc', aspect_ratio: '9:16' });
          setProject(created);
          setProjectsList([{ id: created.id, name: created.name }]);
        }
      } catch (err) {
        notify(`Backend connection error: ${err.message}`);
      }
    }
    bootstrap();
  }, []);

  const refreshProjectsList = async () => {
    const res = await api.listProjects();
    setProjectsList(res.projects || []);
  };

  const handleSelectProject = async (id) => {
    setIsPlaying(false);
    setPreviewRendered(false);
    setPlayhead(0);
    setSelectedItem(null);
    const loaded = await api.getProject(id);
    setProject(loaded);
    setRenderJob({ status: 'idle', progress: 0, message: '' });
  };

  const handleNewProject = async () => {
    const created = await api.createProject({ name: `UGC Ad ${projectsList.length + 1}`, mode: 'ugc' });
    setProject(created);
    setPlayhead(0);
    setSelectedItem(null);
    setPreviewRendered(false);
    await refreshProjectsList();
  };

  const handleLoadDemo = async () => {
    setBusyAction('Creating Demo UGC/SBV Project...');
    try {
      const demo = await api.createDemoProject();
      setProject(demo);
      setPlayhead(0);
      setPreviewRendered(false);
      await refreshProjectsList();
      notify('Demo UGC/SBV project loaded! Click "Auto-Edit with AI" to build the timeline.');
    } catch (err) {
      notify(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleUpdateProject = (patch) => {
    if (!project) return;
    const optimistic = { ...project, ...patch };
    setProject(optimistic);
    clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(async () => {
      try {
        const saved = await api.updateProject(project.id, patch);
        setProject(saved);
      } catch (err) {
        notify(err.message);
      }
    }, 280);
  };

  const handleUpload = async (role, files) => {
    if (!project) return;
    setBusyAction(`Uploading ${role}...`);
    try {
      const res = await api.uploadMedia(project.id, role, files);
      setProject(res.project);
      notify(`Uploaded ${res.uploaded.length} ${role} file(s).`);
    } catch (err) {
      notify(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleAnalyzeSilence = async () => {
    if (!project) return;
    setBusyAction('Cutting silences with FFmpeg...');
    try {
      const updated = await api.analyzeSilence(project.id, project.silence_settings);
      setProject(updated);
      notify(`Kept ${updated.segments?.length || 0} speech cuts (${updated.edited_duration}s).`);
    } catch (err) {
      notify(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleTranscribe = async () => {
    if (!project) return;
    setBusyAction('Generating AI captions...');
    try {
      const updated = await api.transcribe(project.id);
      setProject(updated);
      notify(`Generated ${updated.captions?.length || 0} captions (${updated.transcript_engine}).`);
    } catch (err) {
      notify(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleAutoEdit = async () => {
    if (!project) return;
    if (!project.aroll_path) {
      notify('Upload an A-roll video or click "Load Demo UGC Ad" first.');
      return;
    }
    setIsPlaying(false);
    setPreviewRendered(false);
    setBusyAction('Running AI Auto-Edit (Silence Cut + Captions + B-Roll + SFX + BGM)...');
    try {
      const updated = await api.autoEdit(project.id, {
        script: project.script,
        mode: project.mode,
        silence_settings: project.silence_settings,
      });
      setProject(updated);
      setPlayhead(0);
      notify(
        `AI Edit Ready! ${updated.segments?.length || 0} cuts, ${updated.captions?.length || 0} captions, ${updated.broll_track?.length || 0} B-rolls, ${updated.sfx_track?.length || 0} SFX.`
      );
    } catch (err) {
      notify(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleExportMp4 = async () => {
    if (!project?.aroll_path) {
      notify('Upload an A-roll video first.');
      return;
    }
    setIsPlaying(false);
    setRenderJob({ status: 'running', progress: 5, message: 'Starting FFmpeg export...' });
    try {
      await api.startRender(project.id);
      const timer = setInterval(async () => {
        try {
          const st = await api.getRenderStatus(project.id);
          setRenderJob(st);
          if (st.status === 'done') {
            clearInterval(timer);
            const refreshed = await api.getProject(project.id);
            setProject(refreshed);
            setPreviewRendered(true);
            notify('MP4 Export Complete! Previewing final rendered video.');
          } else if (st.status === 'error') {
            clearInterval(timer);
            notify(st.error || 'Render failed');
          }
        } catch (err) {
          clearInterval(timer);
          notify(err.message);
        }
      }, 900);
    } catch (err) {
      setRenderJob({ status: 'error', progress: 0, message: err.message });
      notify(err.message);
    }
  };

  const handleToggleSegment = (segId) => {
    if (!project) return;
    const nextSegs = (project.segments || []).map((s) =>
      s.id === segId ? { ...s, enabled: s.enabled === false } : s
    );
    handleUpdateProject({ segments: nextSegs });
  };

  const handleAddAssetAtPlayhead = (category, item) => {
    if (!project) return;
    if (category === 'broll') {
      const start = Number(playhead.toFixed(2));
      const dur = Math.min(3.0, Math.max(1.5, item.duration || 2.5));
      const newB = {
        id: `broll-${Date.now()}`,
        asset_id: item.id,
        name: item.name,
        path: item.path,
        start,
        end: Number((start + dur).toFixed(2)),
        clip_offset: 0,
        layout: 'full',
        transition: 'slideleft',
        reason: 'Manual timeline placement',
      };
      handleUpdateProject({ broll_track: [...(project.broll_track || []), newB] });
      setSelectedItem({ type: 'broll', id: newB.id });
    } else if (category === 'sfx') {
      const newS = {
        id: `sfx-${Date.now()}`,
        asset_id: item.id,
        name: item.name,
        path: item.path,
        time: Number(playhead.toFixed(2)),
        volume: 0.55,
      };
      handleUpdateProject({ sfx_track: [...(project.sfx_track || []), newS] });
      setSelectedItem({ type: 'sfx', id: newS.id });
    } else if (category === 'music') {
      handleUpdateProject({
        bgm: {
          ...(project.bgm || {}),
          enabled: true,
          asset_id: item.id,
          name: item.name,
          path: item.path,
          volume: project.bgm?.volume ?? 0.24,
          ducking: true,
        },
      });
      setSelectedItem({ type: 'bgm', id: 'bgm' });
    }
  };

  const handleAddBrollQuick = () => {
    const pool = [...(project?.uploaded_broll || []), ...(library?.broll || [])];
    if (!pool.length) {
      notify('Upload a B-Roll clip in the Media tab first.');
      return;
    }
    handleAddAssetAtPlayhead('broll', pool[0]);
  };

  const aspectRatios = presets?.aspect_ratios || {};

  return (
    <div className="studio-shell">
      {/* Top Studio Bar */}
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge">CF</div>
          <div>
            <div className="brand-title">ClipForge AI</div>
            <div className="brand-sub">UGC & SBV E-Com Video Studio</div>
          </div>
          {projectsList.length > 0 && (
            <select
              className="select"
              style={{ marginLeft: 8, maxWidth: 190 }}
              value={project?.id || ''}
              onChange={(e) => handleSelectProject(e.target.value)}
            >
              {projectsList.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          )}
          <button className="btn btn-sm" onClick={handleNewProject}>
            <Plus size={13} /> New
          </button>
          <button className="btn btn-sm" onClick={handleLoadDemo} disabled={Boolean(busyAction)}>
            <Film size={13} /> Load Demo UGC Ad
          </button>
        </div>

        <div className="topbar-center">
          <select
            className="select"
            value={project?.aspect_ratio || '9:16'}
            onChange={(e) => handleUpdateProject({ aspect_ratio: e.target.value })}
          >
            {Object.entries(aspectRatios).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </select>
        </div>

        <div className="topbar-actions">
          <button
            className="btn btn-magic"
            disabled={!project?.aroll_path || Boolean(busyAction)}
            onClick={handleAutoEdit}
          >
            {busyAction ? <Loader2 size={14} className="spin" /> : <Wand2 size={14} />}
            {busyAction ? 'Processing...' : 'Auto-Edit with AI'}
          </button>

          <button
            className="btn btn-emerald"
            disabled={!project?.aroll_path || renderJob.status === 'running'}
            onClick={handleExportMp4}
          >
            <Sparkles size={14} />
            {renderJob.status === 'running' ? `Exporting ${renderJob.progress}%` : 'Export MP4'}
          </button>

          {project?.last_render?.output_path && (
            <a className="btn btn-primary" href={api.downloadRenderUrl(project.id)}>
              <Download size={14} /> Download
            </a>
          )}

          <button className="btn btn-icon" onClick={() => setShowSettings(true)} title="AI & Library Settings">
            <Settings size={15} />
          </button>
        </div>
      </header>

      {(busyAction || renderJob.status === 'running') && (
        <div
          style={{
            background: '#172554',
            color: '#bfdbfe',
            padding: '5px 16px',
            fontSize: 12,
            display: 'flex',
            justifyContent: 'space-between',
            borderBottom: '1px solid var(--border)',
          }}
        >
          <span>{renderJob.status === 'running' ? renderJob.message : busyAction}</span>
          {renderJob.status === 'running' && <strong>{renderJob.progress}%</strong>}
        </div>
      )}

      {/* Main Studio Body */}
      <div className="workspace-body">
        <LeftSidebar
          project={project}
          presets={presets}
          library={library}
          onUpdateProject={handleUpdateProject}
          onUpload={handleUpload}
          onAnalyzeSilence={handleAnalyzeSilence}
          onTranscribe={handleTranscribe}
          onAddAssetAtPlayhead={handleAddAssetAtPlayhead}
          onRescanLibrary={async () => {
            const res = await api.rescanLibrary();
            setLibrary(res);
            notify('Local asset libraries rescanned.');
          }}
          busyAction={busyAction}
        />

        <VideoPreview
          project={project}
          playhead={playhead}
          setPlayhead={setPlayhead}
          isPlaying={isPlaying}
          setIsPlaying={setIsPlaying}
          previewRendered={previewRendered}
          setPreviewRendered={setPreviewRendered}
        />

        <RightInspector
          project={project}
          presets={presets}
          library={library}
          selectedItem={selectedItem}
          onUpdateProject={handleUpdateProject}
          onToggleSegment={handleToggleSegment}
        />
      </div>

      {/* Bottom Multi-Track Timeline */}
      <Timeline
        project={project}
        playhead={playhead}
        setPlayhead={setPlayhead}
        selectedItem={selectedItem}
        setSelectedItem={setSelectedItem}
        onToggleSegment={handleToggleSegment}
        onAddBrollAtPlayhead={handleAddBrollQuick}
      />

      {showSettings && settings && (
        <SettingsModal
          settings={settings}
          onSave={async (next) => {
            const saved = await api.updateSettings(next);
            setSettings(saved);
          }}
          onRescan={async () => {
            const res = await api.rescanLibrary();
            setLibrary(res);
          }}
          onClose={() => setShowSettings(false)}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
