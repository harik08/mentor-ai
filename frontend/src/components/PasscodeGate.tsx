import { useState } from 'react';
import { API_BASE } from '../config';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';

export function PasscodeGate({ onSuccess }: { onSuccess: () => void }) {
  const [password, setPassword] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  return <div className="passcode-container"><form className="passcode-card" onSubmit={async event => {
    event.preventDefault();
    if (pending) return;
    setPending(true); setError('');
    try {
      await fetchJsonWithRetry(`${API_BASE}/api/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) }, { retries: 0 });
      setPassword(''); onSuccess();
    } catch (failure) { setError(getErrorMessage(failure, 'Could not sign in. Please try again.')); }
    finally { setPending(false); }
  }}>
    <h1 className="passcode-title">Mentor AI</h1>
    <p className="passcode-subtitle">Your private mentor</p>
    <label htmlFor="owner-password">Password</label>
    <input id="owner-password" className="settings-input" type="password" autoComplete="current-password" autoFocus required maxLength={256} value={password} onChange={event => setPassword(event.target.value)} />
    {error && <p role="alert" className="passcode-error-msg">{error}</p>}
    <button className="btn-primary" type="submit" disabled={pending}>{pending ? 'Signing in…' : 'Sign in'}</button>
    <p className="settings-field-desc">This device stays signed in for 30 days. Log out on shared devices.</p>
  </form></div>;
}
