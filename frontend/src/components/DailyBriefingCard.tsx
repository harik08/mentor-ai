import React, { useEffect, useState } from 'react';
import { API_BASE } from '../config';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';
import type { DailyBriefing, BriefingAction } from '../types';

interface DailyBriefingCardProps {
    userId: number;
    onActionAccepted?: () => void;
    onNotify?: (text: string, kind?: 'error' | 'success' | 'info') => void;
}

const todayKey = () => new Date().toISOString().slice(0, 10);

export const DailyBriefingCard: React.FC<DailyBriefingCardProps> = ({ userId, onActionAccepted, onNotify }) => {
    const dismissKey = `mentor_briefing_dismissed_${todayKey()}`;
    const [briefing, setBriefing] = useState<DailyBriefing | null>(null);
    const [dismissed, setDismissed] = useState<boolean>(() => {
        return localStorage.getItem(`mentor_briefing_dismissed_${todayKey()}`) === 'true';
    });
    const [expanded, setExpanded] = useState<boolean>(false);
    const [refreshing, setRefreshing] = useState<boolean>(false);
    const [acceptedTitles, setAcceptedTitles] = useState<Record<string, boolean>>({});

    useEffect(() => {
        let isMounted = true;
        const fetchBriefing = async () => {
            try {
                const data = await fetchJsonWithRetry<{ briefing: DailyBriefing | null }>(
                    `${API_BASE}/api/briefing/today?user_id=${userId}`,
                    {},
                    { retries: 1 },
                );
                if (isMounted) setBriefing(data.briefing);
            } catch {
                // Silent
            }
        };
        fetchBriefing();
        return () => {
            isMounted = false;
        };
    }, [userId]);

    const handleDismiss = () => {
        localStorage.setItem(dismissKey, 'true');
        setDismissed(true);
    };

    const handleRefresh = async () => {
        setRefreshing(true);
        try {
            const data = await fetchJsonWithRetry<{ briefing: DailyBriefing }>(
                `${API_BASE}/api/briefing/generate?user_id=${userId}`,
                { method: 'POST' },
                { retries: 0 },
            );
            setBriefing(data.briefing);
            setExpanded(true);
            localStorage.removeItem(dismissKey);
            setDismissed(false);
            onNotify?.('Daily analysis refreshed', 'success');
        } catch (err) {
            onNotify?.(getErrorMessage(err, 'Could not refresh analysis right now.'), 'error');
        } finally {
            setRefreshing(false);
        }
    };

    const handleAccept = async (action: BriefingAction) => {
        try {
            await fetchJsonWithRetry(
                `${API_BASE}/api/goals`,
                {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        user_id: userId,
                        title: action.title,
                        category: action.category || 'Personal',
                        due_date: '',
                        checklist: [],
                    }),
                },
                { retries: 0 },
            );
            setAcceptedTitles((prev) => ({ ...prev, [action.title]: true }));
            onActionAccepted?.();
            onNotify?.('Added to your focus goals', 'success');
        } catch (err) {
            onNotify?.(getErrorMessage(err, 'Could not add that goal.'), 'error');
        }
    };

    if (dismissed || !briefing || (!briefing.message && !briefing.progress_summary)) {
        return null;
    }

    const actions = briefing.suggested_actions || [];
    const hasDetails = !!(briefing.progress_summary || briefing.direction_note || actions.length > 0);

    return (
        <div className="daily-briefing-card">
            <div className="briefing-top">
                <div className="briefing-heading">
                    <span className="briefing-icon" aria-hidden="true">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                            <circle cx="12" cy="12" r="4" />
                            <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
                        </svg>
                    </span>
                    <span className="briefing-title">Today&apos;s Briefing</span>
                </div>
                <div className="briefing-top-actions">
                    <button className="briefing-refresh" onClick={handleRefresh} disabled={refreshing} title="Re-analyze my day">
                        {refreshing ? 'Analyzing…' : 'Refresh'}
                    </button>
                    <button className="briefing-dismiss" onClick={handleDismiss} aria-label="Dismiss briefing">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
                    </button>
                </div>
            </div>

            {briefing.message && <p className="briefing-message">{briefing.message}</p>}

            {hasDetails && (
                <button className="briefing-toggle" onClick={() => setExpanded((v) => !v)}>
                    {expanded ? 'Hide details' : 'See progress & suggestions'}
                </button>
            )}

            {expanded && (
                <div className="briefing-details">
                    {briefing.progress_summary && (
                        <div className="briefing-block">
                            <span className="briefing-block-label">Progress</span>
                            <p>{briefing.progress_summary}</p>
                        </div>
                    )}
                    {briefing.direction_note && (
                        <div className="briefing-block">
                            <span className="briefing-block-label">Direction</span>
                            <p>{briefing.direction_note}</p>
                        </div>
                    )}
                    {actions.length > 0 && (
                        <div className="briefing-block">
                            <span className="briefing-block-label">Suggested actions</span>
                            <div className="briefing-actions-list">
                                {actions.map((a: BriefingAction, idx: number) => (
                                    <div key={idx} className="briefing-action-item">
                                        <div className="briefing-action-text">
                                            <span className="briefing-action-title">{a.title}</span>
                                            {a.rationale && <span className="briefing-action-why">{a.rationale}</span>}
                                        </div>
                                        {acceptedTitles[a.title] ? (
                                            <span className="briefing-action-added">Added ✓</span>
                                        ) : (
                                            <button className="briefing-action-add" onClick={() => handleAccept(a)}>+ Add goal</button>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            )}
        </div>
    );
};

export default DailyBriefingCard;
