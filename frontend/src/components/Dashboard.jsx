/**
 * Dashboard 主面板 — 舆情+行程总览
 */
import React from 'react';

export default function Dashboard({ trendData, itineraryData }) {
  return (
    <div style={styles.container}>
      <h3 style={styles.title}>📊 贵阳文旅总览</h3>
      <div style={styles.stats}>
        <StatCard icon="🌤️" label="天气" value="晴 28°C" />
        <StatCard icon="👥" label="整体人流" value="适中" />
        <StatCard icon="🚗" label="拥堵路段" value="3处" />
        <StatCard icon="📈" label="热搜话题" value="12条" />
      </div>
    </div>
  );
}

function StatCard({ icon, label, value }) {
  return (
    <div style={styles.card}>
      <span style={styles.icon}>{icon}</span>
      <div>
        <div style={styles.label}>{label}</div>
        <div style={styles.value}>{value}</div>
      </div>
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
  stats: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: 8,
  },
  card: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    padding: 10,
    background: '#f8f9fa',
    borderRadius: 8,
  },
  icon: { fontSize: 24 },
  label: { fontSize: 12, color: '#888' },
  value: { fontSize: 16, fontWeight: 600, color: '#333' },
};
