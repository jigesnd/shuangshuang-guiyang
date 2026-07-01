/**
 * 行程推荐面板
 * 展示 AI 生成的行程规划 + 实时状态
 */
import React, { useState } from 'react';
import FeedbackButton from './FeedbackButton';

const API_BASE = 'http://localhost:8000/api/v1';

export default function ItineraryPanel({ userLocation, onPlanReady }) {
  const [loading, setLoading] = useState(false);
  const [itinerary, setItinerary] = useState(null);
  const [prefs, setPrefs] = useState('避暑,美食,文化');
  const [hours, setHours] = useState(6);

  const handlePlan = async () => {
    if (!userLocation || loading) return;

    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/itinerary`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_lat: userLocation.lat,
          user_lng: userLocation.lng,
          preferences: prefs.split(',').map((s) => s.trim()),
          duration_hours: hours,
        }),
      });
      const data = await res.json();
      setItinerary(data);
      onPlanReady?.(data);
    } catch (err) {
      console.error('行程规划失败:', err);
    } finally {
      setLoading(false);
    }
  };

  const crowdEmoji = { low: '🟢', medium: '🟡', high: '🔴' };

  return (
    <div style={styles.container}>
      <h3 style={styles.title}>🗺️ 智能行程规划</h3>

      {/* 偏好设置 */}
      <div style={styles.config}>
        <div style={styles.field}>
          <label>偏好标签</label>
          <input
            style={styles.input}
            value={prefs}
            onChange={(e) => setPrefs(e.target.value)}
            placeholder="如: 避暑,美食,文化"
          />
        </div>
        <div style={styles.field}>
          <label>时长 (小时)</label>
          <select
            style={styles.select}
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
          >
            {[2, 4, 6, 8, 12, 24].map((h) => (
              <option key={h} value={h}>{h} 小时</option>
            ))}
          </select>
        </div>
        <button style={styles.planBtn} onClick={handlePlan} disabled={loading}>
          {loading ? '规划中...' : '🎯 生成行程'}
        </button>
      </div>

      {/* 行程结果 */}
      {itinerary && itinerary.itinerary && (
        <div style={styles.result}>
          {itinerary.itinerary.map((step, i) => (
            <div key={i} style={styles.step}>
              <div style={styles.stepHeader}>
                <span style={styles.stepTime}>{step.time_slot}</span>
                <span style={styles.crowdStatus}>
                  {crowdEmoji[step.crowd_status] || '⚪'}
                </span>
              </div>
              <div style={styles.stepName}>
                {step.order}. {step.poi_name}
                <span style={styles.stepCat}>{step.poi_category}</span>
              </div>
              <div style={styles.stepTip}>💡 {step.travel_tip}</div>
            </div>
          ))}
          <FeedbackButton query="行程规划" answer={JSON.stringify(itinerary.itinerary)} />
        </div>
      )}
    </div>
  );
}

const styles = {
  container: {
    background: 'white',
    borderRadius: 12,
    padding: 16,
    boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
  },
  title: { fontSize: 16, marginBottom: 12 },
  config: { display: 'flex', flexDirection: 'column', gap: 8 },
  field: { display: 'flex', flexDirection: 'column', gap: 4 },
  input: {
    padding: '6px 10px',
    border: '1px solid #ddd',
    borderRadius: 6,
    fontSize: 13,
  },
  select: {
    padding: '6px 10px',
    border: '1px solid #ddd',
    borderRadius: 6,
    fontSize: 13,
  },
  planBtn: {
    padding: '8px 16px',
    background: '#667eea',
    color: 'white',
    border: 'none',
    borderRadius: 8,
    fontSize: 14,
    cursor: 'pointer',
    marginTop: 4,
  },
  result: { marginTop: 16 },
  step: {
    padding: '10px 12px',
    marginBottom: 8,
    background: '#f8f9fa',
    borderRadius: 8,
    borderLeft: '3px solid #27ae60',
  },
  stepHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  stepTime: { fontSize: 12, color: '#888', fontWeight: 500 },
  crowdStatus: { fontSize: 14 },
  stepName: { fontSize: 14, fontWeight: 600, color: '#333' },
  stepCat: {
    fontSize: 10,
    background: '#e8ecf1',
    color: '#555',
    padding: '2px 6px',
    borderRadius: 10,
    marginLeft: 8,
  },
  stepTip: { fontSize: 12, color: '#666', marginTop: 4 },
};
