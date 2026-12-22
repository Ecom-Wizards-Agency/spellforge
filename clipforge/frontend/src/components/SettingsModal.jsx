import React, { useState } from 'react';
import { X, RefreshCw, FolderPlus } from 'lucide-react';

export default function SettingsModal({ settings, onSave, onRescan, onClose }) {
  const [draft, setDraft] = useState(() => JSON.parse(JSON.stringify(settings)));
  const [newFolder, setNewFolder] = useState({ broll: '', sfx: '', music: '' });
  const [scanning, setScanning] = useState(false);

  const addFolder = (cat) => {
    const val = newFolder[cat].trim();
    if (!val) return;
    setDraft((prev) => ({
      ...prev,
      library_folders: {
        ...prev.library_folders,
        [cat]: [...(prev.library_folders?.[cat] || []), val],
      },
    }));
    setNewFolder((p) => ({ ...p, [cat]: '' }));
  };

  const removeFolder = (cat, idx) => {
    setDraft((prev) => ({
      ...prev,
      library_folders: {
        ...prev.library_folders,
        [cat]: (prev.library_folders?.[cat] || []).filter((_, i) => i !== idx),
      },
    }));
  };

  const handleSaveAndRescan = async () => {
    setScanning(true);
    try {
      await onSave(draft);
      await onRescan();
      onClose();
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h3 style={{ margin: 0, fontSize: 16 }}>AI Engine & Local Asset Folders</h3>
          <button className="btn btn-sm btn-icon" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="card">
          <div className="card-title">Speech & Script AI Engine</div>
          <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>Local Whisper Model Size</label>
          <select
            className="select"
            value={draft.whisper_model || 'base'}
            onChange={(e) => setDraft({ ...draft, whisper_model: e.target.value })}
          >
            <option value="tiny">tiny (Fastest)</option>
            <option value="base">base (Recommended balance)</option>
            <option value="small">small (Higher accuracy)</option>
          </select>

          <label style={{ fontSize: 12, color: 'var(--text-muted)' }}>Script-to-B-Roll Matcher</label>
          <select
            className="select"
            value={draft.ai_provider || 'local'}
            onChange={(e) => setDraft({ ...draft, ai_provider: e.target.value })}
          >
            <option value="local">100% Local Smart Matcher (No API key needed)</option>
            <option value="gemini">Gemini Flash (Optional API key)</option>
            <option value="openai">OpenAI GPT-4o-mini (Optional API key)</option>
          </select>

          {draft.ai_provider === 'gemini' && (
            <input
              className="input"
              type="password"
              placeholder="Paste Gemini API Key"
              value={draft.gemini_api_key || ''}
              onChange={(e) => setDraft({ ...draft, gemini_api_key: e.target.value })}
            />
          )}
          {draft.ai_provider === 'openai' && (
            <input
              className="input"
              type="password"
              placeholder="Paste OpenAI API Key"
              value={draft.openai_api_key || ''}
              onChange={(e) => setDraft({ ...draft, openai_api_key: e.target.value })}
            />
          )}
        </div>

        {(['broll', 'sfx', 'music']).map((cat) => (
          <div className="card" key={cat}>
            <div className="card-title">{cat.toUpperCase()} Local Folders</div>
            {(draft.library_folders?.[cat] || []).map((folder, i) => (
              <div key={i} className="asset-row">
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {folder}
                </span>
                <button className="btn btn-sm" onClick={() => removeFolder(cat, i)}>
                  Remove
                </button>
              </div>
            ))}
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder={`Add local ${cat} folder path (e.g. C:\\Videos\\Product_Broll)`}
                value={newFolder[cat]}
                onChange={(e) => setNewFolder({ ...newFolder, [cat]: e.target.value })}
              />
              <button className="btn btn-sm" onClick={() => addFolder(cat)}>
                <FolderPlus size={13} /> Add
              </button>
            </div>
          </div>
        ))}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={scanning} onClick={handleSaveAndRescan}>
            <RefreshCw size={13} /> {scanning ? 'Saving & Scanning...' : 'Save & Rescan Libraries'}
          </button>
        </div>
      </div>
    </div>
  );
}
