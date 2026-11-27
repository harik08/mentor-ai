import { privateFetch } from '../../utils/apiClient';
import React, { useState } from 'react';
import { API_BASE } from '../../config';
import type { MemoryItem } from '../../types';
import { EmptyState } from './SectionHeader';
import { formatDisplayDate } from './formatDisplayDate';

export interface MemoryListProps {
  title: string;
  category: string;
  items: MemoryItem[];
  userId: string;
  onRefresh: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const MemoryList: React.FC<MemoryListProps> = ({
  title,
  category,
  items,
  userId,
  onRefresh,
  onNotify,
}) => {
  const [isAdding, setIsAdding] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editContent, setEditContent] = useState('');
  const [loading, setLoading] = useState(false);

  const handleAdd = async () => {
    if (!newContent.trim()) return;
    setLoading(true);
    try {
      const res = await privateFetch(`${API_BASE}/api/memories`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: Number(userId), category, content: newContent.trim() }),
      });
      if (!res.ok) throw new Error('Memory save failed');
      if (res.ok) {
        setNewContent('');
        setIsAdding(false);
        onRefresh();
        onNotify?.({ title: 'Memory Saved', desc: 'New memory item created.', type: 'success' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to add memory item.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  const handleUpdate = async (id: number) => {
    if (!editContent.trim()) return;
    setLoading(true);
    try {
      const res = await privateFetch(`${API_BASE}/api/memories/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: editContent.trim() }),
      });
      if (!res.ok) throw new Error('Memory update failed');
      if (res.ok) {
        setEditingId(null);
        onRefresh();
        onNotify?.({ title: 'Memory Updated', desc: 'Memory item updated.', type: 'success' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to update memory.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: number) => {
    setLoading(true);
    try {
      const res = await privateFetch(`${API_BASE}/api/memories/${id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Memory deletion failed');
      if (res.ok) {
        onRefresh();
        onNotify?.({ title: 'Memory Deleted', desc: 'Memory item removed.', type: 'info' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to delete memory.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="memory-category-block">
      <div className="memory-category-header">
        <h4 className="memory-category-title">{title}<span className="settings-fold-count has-items">{items.length}</span></h4>
        <button
          className="btn-secondary btn--sm"
          onClick={() => setIsAdding(!isAdding)}
        >
          {isAdding ? 'Cancel' : '+ Add'}
        </button>
      </div>

      {isAdding && (
        <div className="memory-add-box">
          <input
            type="text"
            className="settings-input"
            placeholder={`Add a new ${title.toLowerCase()}...`}
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleAdd()}
            autoFocus
          />
          <button className="btn-primary btn--sm" onClick={handleAdd} disabled={loading}>
            Save
          </button>
        </div>
      )}

      <div className="memory-items-list">
        {items.length === 0 ? (
          <EmptyState>No items recorded in {title.toLowerCase()}.</EmptyState>
        ) : (
          items.map((item) => (
            <div key={item.id} className="memory-item-row">
              {editingId === item.id ? (
                <div className="memory-edit-box">
                  <input
                    type="text"
                    className="settings-input"
                    value={editContent}
                    onChange={(e) => setEditContent(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleUpdate(item.id)}
                    autoFocus
                  />
                  <div className="memory-item-actions">
                    <button className="btn-primary btn--sm" onClick={() => handleUpdate(item.id)}>
                      Save
                    </button>
                    <button className="btn-secondary btn--sm" onClick={() => setEditingId(null)}>
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <span className="memory-item-content">{item.content}<small className="memory-item-meta">
                    {item.source_kind === 'owner' ? 'You supplied this' : item.source_kind === 'derived' ? 'AI interpretation' : 'Older memory · source unverified'}
                    {item.updated_at && ` · ${formatDisplayDate(item.updated_at)}`}
                  </small></span>
                  <div className="memory-item-actions">
                    <button
                      className="memory-action-icon-btn"
                      onClick={() => {
                        setEditingId(item.id);
                        setEditContent(item.content);
                      }}
                      title="Edit memory"
                      aria-label="Edit memory"
                    >
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M12 20h9" />
                        <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
                      </svg>
                    </button>
                    <button
                      className="memory-action-icon-btn is-danger"
                      onClick={() => handleDelete(item.id)}
                      title="Delete memory"
                      aria-label="Delete memory"
                    >
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                      </svg>
                    </button>
                  </div>
                </>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
