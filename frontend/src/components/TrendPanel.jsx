/**
 * 实时舆情面板
 * 展示微博热搜、抖音热榜中与贵阳相关的内容
 */
import React, { useState, useEffect } from 'react';

const API_BASE = 'http://localhost:8000/api/v1';

export default function TrendPanel({ fullWidth = false }) {
  const [trends, setTrends] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchTrends();
    // 每5分钟自动刷新
    const interval = setInterval(fetchTrends, 300000);
    return () => clearInterval(interval);
  }, []);

  const fetchTrends = async () => {
    try {
      setLoading(true);
      const res = await fetch(`${API_BASE}/trends?limit=15`);
      const data = await res.json();
      setTrends(data.trends || []);
      setError(null);
    } catch (err) {
      setError('舆情数据获取中...');
    } finally {
      setLoading(false);
    }
  };

  const getHeatColor = (heat) => {
    if (heat > 0.7) return '#e74c3c';
    if (heat > 0.4) return '#f39c12';
    return '#27ae60';
  };

  return (
    <div style={{
      ...styles.container,
      ...(fullWidth ? { maxWidth: 1200, margin: '0 auto' } : {}),
    }}>
      <div style={styles.header}>
        <h3 style={styles.title}>📊 实时舆情</h3>
        <button style={styles.refreshBtn} onClick={fetchTrends} disabled={loading}>
          {loading ? '🔄' : '🔃'}
        </button>
      </div>

      {error && <div style={styles.error}>{error}</div>}

      {!loading && trends.length === 0 && (
        <div style={styles.empty}>暂无相关舆情数据</div>
      )}

      <div style={styles.list}>
        {trends.map((t, i) => (
          <div key={i} style={styles.item}>
            <div style={styles.itemHeader}>
              <span style={styles.source}>
                {t.source === 'weibo_hot' ? '🧣 微博' : '🎵 抖音'}
              </span>
              <span style={{
                ...styles.heat,
                color: getHeatColor(t.heat_score),
              }}>
                🔥 {t.heat_score.toFixed(2)}
              </span>
            </div>
            <div style={styles.itemTitle}>{t.title}</div>
            {t.keywords && t.keywords.length > 0 && (
              <div style={styles.keywords}>
                {t.keywords.map((kw, j) => (
                  <span key={j} style={styles.keywordTag}>{kw}</span>
                ))}
              </div>
            )}
          </div>
        ))}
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
    maxHeight: fullWidth ? 'none' : 400,
    overflow: 'auto',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  title: { fontSize: 16 },
  refreshBtn: {
    border: 'none',
    background: '#f0f0f0',
    borderRadius: 6,
    padding: '4px 8px',
    cursor: 'pointer',
    fontSize: 14,
  },
  error: { color: '#999', textAlign: 'center', padding: 20 },
  empty: { color: '#999', textAlign: 'center', padding: 20 },
  list: { display: 'flex', flexDirection: 'column', gap: 8 },
  item: {
    padding: '10px 12px',
    background: '#f8f9fa',
    borderRadius: 8,
    borderLeft: '3px solid #667eea',
  },
  itemHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  source: { fontSize: 11, color: '#888' },
  heat: { fontSize: 12, fontWeight: 600 },
  itemTitle: { fontSize: 14, fontWeight: 500, color: '#333', lineHeight: 1.4 },
  keywords: { display: 'flex', gap: 4, marginTop: 6, flexWrap: 'wrap' },
  keywordTag: {
    fontSize: 10,
    padding: '2px 6px',
    background: '#e8ecf1',
    borderRadius: 10,
    color: '#555',
  },
};
