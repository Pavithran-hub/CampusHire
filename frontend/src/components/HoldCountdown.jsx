import { useEffect, useState } from "react";

export default function HoldCountdown({ expiresAt, onExpire }) {
  const [remainingMs, setRemainingMs] = useState(() =>
    expiresAt ? new Date(expiresAt).getTime() - Date.now() : 0
  );

  useEffect(() => {
    if (!expiresAt) return;
    const tick = () => {
      const diff = new Date(expiresAt).getTime() - Date.now();
      setRemainingMs(diff);
      if (diff <= 0 && onExpire) {
        onExpire();
      }
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [expiresAt, onExpire]);

  if (!expiresAt) return null;
  if (remainingMs <= 0) {
    return <span className="font-semibold text-red-600">Hold expired</span>;
  }

  const totalSec = Math.ceil(remainingMs / 1000);
  const mins = Math.floor(totalSec / 60);
  const secs = String(totalSec % 60).padStart(2, "0");

  return (
    <span className="font-mono font-semibold text-amber-700">
      {mins}:{secs} left to confirm
    </span>
  );
}
