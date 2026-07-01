/**
 * 用户反馈按钮组件
 * 收集显式反馈："这个建议有用吗？" 👍/👎 + 1-5 评分
 * 用于驱动 RAGAS 时效性准确率指标的在线学习
 */
import React, { useState } from 'react';
import toast from 'react-hot-toast';

const API_BASE = 'http://localhost:8000/api/v1';

export default function FeedbackButton({ sessionId, query, answer }) {
  const [rated, setRated] = useState(false);
  const [rating, setRating] = useState(0);
  const [hoverRating, setHoverRating] = useState(0);
  const [showDetail, setShowDetail] = useState(false);

  const handleUseful = async (useful) => {
    if (rated) return;

    try {
      await fetch(`${API_BASE}/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId || 'anonymous',
          query,
          answer,
          rating: useful ? 5 : 1,
          useful,
        }),
      });
      setRated(true);
      toast.success(useful ? '感谢你的反馈！😊' : '我们会继续改进！💪');
    } catch (err) {
      toast.error('反馈提交失败');
    }
  };

  const handleRating = async (score) => {
    setRating(score);
    try {
      await fetch(`${API_BASE}/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId || 'anonymous',
          query,
          answer,
          rating: score,
        }),
      });
      setRated(true);
      toast.success(`感谢 ${score} 星评价！⭐`);
    } catch (err) {
      toast.error('评价提交失败');
    }
  };

  if (rated) {
    return (
      <div style={styles.container}>
        <span style={styles.thanks}>✅ 感谢反馈！</span>
      </div>
    );
  }

  return (
    <div style={styles.container}>
      <div style={styles.label}>这个建议有用吗？</div>
      <div style={styles.buttons}>
        <button style={styles.usefulBtn} onClick={() => handleUseful(true)} title="有用">
          👍
        </button>
        <button style={styles.usefulBtn} onClick={() => handleUseful(false)} title="没用">
          👎
        </button>
        <button
          style={styles.detailBtn}
          onClick={() => setShowDetail(!showDetail)}
        >
          {showDetail ? '收起' : '详细评价'}
        </button>
      </div>

      {showDetail && (
        <div style={styles.ratingRow}>
          {[1, 2, 3, 4, 5].map((star) => (
            <span
              key={star}
              style={{
                ...styles.star,
                color: star <= (hoverRating || rating) ? '#f39c12' : '#ccc',
              }}
              onMouseEnter={() => setHoverRating(star)}
              onMouseLeave={() => setHoverRating(0)}
              onClick={() => handleRating(star)}
            >
              ★
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

const styles = {
  container: {
    marginTop: 12,
    padding: '10px 12px',
    background: '#fafafa',
    borderRadius: 8,
    textAlign: 'center',
  },
  label: { fontSize: 13, color: '#888', marginBottom: 6 },
  buttons: { display: 'flex', gap: 8, justifyContent: 'center' },
  usefulBtn: {
    width: 40,
    height: 36,
    border: '1px solid #ddd',
    borderRadius: 8,
    background: 'white',
    fontSize: 18,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  detailBtn: {
    border: '1px solid #ddd',
    borderRadius: 8,
    background: 'white',
    fontSize: 12,
    padding: '0 10px',
    cursor: 'pointer',
    color: '#888',
  },
  ratingRow: {
    marginTop: 8,
    display: 'flex',
    gap: 4,
    justifyContent: 'center',
  },
  star: {
    fontSize: 24,
    cursor: 'pointer',
    transition: 'color 0.15s',
  },
  thanks: { color: '#27ae60', fontSize: 13 },
};
