import React, { useState, useEffect, useRef } from 'react';

interface PasscodeGateProps {
  onSuccess: () => void;
}

export const PasscodeGate: React.FC<PasscodeGateProps> = ({ onSuccess }) => {
  const [pin, setPin] = useState<string>('');
  const [error, setError] = useState<boolean>(false);
  const [shake, setShake] = useState<boolean>(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const CORRECT_PIN = '0808';

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleDigit = (digit: string) => {
    if (pin.length < 4) {
      const newPin = pin + digit;
      setPin(newPin);
      setError(false);
      if (newPin.length === 4) {
        verifyPin(newPin);
      }
    }
  };

  const handleDelete = () => {
    if (pin.length > 0) {
      setPin(prev => prev.slice(0, -1));
      setError(false);
    }
  };

  const verifyPin = (inputPin: string) => {
    if (inputPin === CORRECT_PIN) {
      localStorage.setItem('mentor_authenticated', 'true');
      onSuccess();
    } else {
      setError(true);
      setShake(true);
      setTimeout(() => {
        setShake(false);
        setPin('');
      }, 500);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key >= '0' && e.key <= '9') {
      handleDigit(e.key);
    } else if (e.key === 'Backspace') {
      handleDelete();
    } else if (e.key === 'Enter' && pin.length === 4) {
      verifyPin(pin);
    }
  };

  return (
    <div 
      className="passcode-container"
      tabIndex={0}
      onKeyDown={handleKeyDown}
      onClick={() => inputRef.current?.focus()}
    >
      {/* Hidden input for mobile keyboard support */}
      <input
        ref={inputRef}
        type="password"
        pattern="[0-9]*"
        inputMode="numeric"
        maxLength={4}
        value={pin}
        onChange={(e) => {
          const val = e.target.value;
          if (/^\d*$/.test(val) && val.length <= 4) {
            setPin(val);
            setError(false);
            if (val.length === 4) {
              verifyPin(val);
            }
          }
        }}
        className="passcode-hidden-input"
      />

      <div className={`passcode-card ${shake ? 'shake' : ''}`}>
        <div className="passcode-header">
          <div className="passcode-icon-ring">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
              <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
            </svg>
          </div>
          <h2 className="passcode-title">Mentor AI</h2>
          <p className="passcode-subtitle">Enter passcode to unlock</p>
        </div>

        {/* PIN Indicators */}
        <div className="passcode-dots">
          {[0, 1, 2, 3].map((index) => (
            <div
              key={index}
              className={`passcode-dot ${index < pin.length ? 'filled' : ''} ${error ? 'error' : ''}`}
            />
          ))}
        </div>

        {error && <p className="passcode-error-msg">Incorrect passcode. Try again.</p>}

        {/* Keypad */}
        <div className="passcode-keypad">
          {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((digit) => (
            <button
              key={digit}
              type="button"
              className="keypad-btn"
              onClick={(e) => {
                e.stopPropagation();
                handleDigit(digit);
              }}
            >
              {digit}
            </button>
          ))}
          <div className="keypad-btn empty"></div>
          <button
            type="button"
            className="keypad-btn"
            onClick={(e) => {
              e.stopPropagation();
              handleDigit('0');
            }}
          >
            0
          </button>
          <button
            type="button"
            className="keypad-btn action-btn"
            onClick={(e) => {
              e.stopPropagation();
              handleDelete();
            }}
            title="Delete"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 4H8l-7 8 7 8h13a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2z"></path>
              <line x1="18" y1="9" x2="12" y2="15"></line>
              <line x1="12" y1="9" x2="18" y2="15"></line>
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
};
