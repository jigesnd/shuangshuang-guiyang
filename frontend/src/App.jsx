/**
 * 爽爽贵阳 · 主应用组件
 *
 * 布局: 左右双面板
 * ┌──────────────────────────────────────────────┐
 * │  🏙️ 爽爽贵阳 · 实时文旅助手                    │
 * ├────────────────────┬─────────────────────────┤
 * │  📊 实时舆情面板    │  🗺️ 行程推荐面板         │
 * │  - 热搜关键词云     │  - 当前推荐路线          │
 * │  - 各景点人流热力图 │  - AI 推荐理由           │
 * │  - 活动时间线       │  - "有用吗?" 反馈按钮    │
 * │                    │  - 地图视图             │
 * ├────────────────────┴─────────────────────────┤
 * │  💬 对话输入框                                │
 * └──────────────────────────────────────────────┘
 */
import React, { useState, useRef, useEffect } from 'react';
import Dashboard from './components/Dashboard';
import TrendPanel from './components/TrendPanel';
import ItineraryPanel from './components/ItineraryPanel';
import MapView from './components/MapView';
import toast, { Toaster } from 'react-hot-toast';

const API_BASE = 'http://localhost:8000/api/v1';

export default function App() {
  const [activeTab, setActiveTab] = useState('chat'); // chat | trends | map
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [userLocation, setUserLocation] = useState(null);
  const [trendData, setTrendData] = useState(null);

  const chatEndRef = useRef(null);

  // 获取用户位置
  useEffect(() => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setUserLocation({
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
          });
        },
        () => {
          // 默认贵阳中心
          setUserLocation({ lat: 26.65, lng: 106.63 });
        }
      );
    } else {
      setUserLocation({ lat: 26.65, lng: 106.63 });
    }
  }, []);

  // 自动滚动到底部
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // 发送消息
  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const userMsg = { role: 'user', content: input };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: userMsg.content,
          user_lat: userLocation?.lat,
          user_lng: userLocation?.lng,
          session_id: sessionId,
          stream: false,
        }),
      });

      const data = await res.json();
      if (!sessionId) setSessionId(data.session_id);

      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.answer, pois: data.recommended_pois },
      ]);
    } catch (err) {
      toast.error('请求失败，请检查后端服务是否启动');
    } finally {
      setLoading(false);
    }
  };

  // 键盘快捷键
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div style={styles.app}>
      <Toaster position="top-center" />

      {/* 顶部导航 */}
      <header style={styles.header}>
        <h1 style={styles.title}>🏙️ 爽爽贵阳 · 实时文旅助手</h1>
        <nav style={styles.nav}>
          {['chat', 'trends', 'map'].map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              style={{
                ...styles.navBtn,
                ...(activeTab === tab ? styles.navBtnActive : {}),
              }}
            >
              {tab === 'chat' && '💬 对话'}
              {tab === 'trends' && '📊 舆情'}
              {tab === 'map' && '🗺️ 地图'}
            </button>
          ))}
        </nav>
      </header>

      {/* 主内容区 */}
      <main style={styles.main}>
        {activeTab === 'chat' && (
          <div style={styles.chatLayout}>
            {/* 对话区 */}
            <div style={styles.chatArea}>
              <div style={styles.messageList}>
                {messages.length === 0 && (
                  <div style={styles.welcome}>
                    <h2>👋 欢迎来到爽爽贵阳！</h2>
                    <p>我是你的实时文旅助手，可以帮你：</p>
                    <ul>
                      <li>📍 基于实时人流推荐最佳去处</li>
                      <li>🌤️ 结合天气规划一日行程</li>
                      <li>📊 查看最新贵阳文旅热搜</li>
                      <li>🚗 避开拥堵，玩得更尽兴</li>
                    </ul>
                    <p style={{ color: '#888', marginTop: 12 }}>
                      试试问："现在贵阳哪里人少又凉快？"
                    </p>
                  </div>
                )}
                {messages.map((msg, i) => (
                  <div
                    key={i}
                    style={{
                      ...styles.message,
                      ...(msg.role === 'user' ? styles.userMsg : styles.assistantMsg),
                    }}
                  >
                    <div style={styles.msgRole}>
                      {msg.role === 'user' ? '🧑 你' : '🏙️ 爽爽'}
                    </div>
                    <div style={styles.msgContent}>{msg.content}</div>
                    {msg.pois && msg.pois.length > 0 && (
                      <div style={styles.poiCards}>
                        {msg.pois.map((poi, j) => (
                          <div key={j} style={styles.poiCard}>
                            <strong>{poi.name}</strong>
                            <span style={styles.poiCat}>{poi.category}</span>
                            <p style={styles.poiExp}>{poi.explanation}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {loading && <div style={styles.typing}>爽爽正在思考...</div>}
                <div ref={chatEndRef} />
              </div>

              {/* 输入框 */}
              <div style={styles.inputArea}>
                <textarea
                  style={styles.input}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder='问我任何关于贵阳旅游的问题，如"现在甲秀楼人多吗？"'
                  rows={2}
                  disabled={loading}
                />
                <button
                  style={styles.sendBtn}
                  onClick={handleSend}
                  disabled={loading || !input.trim()}
                >
                  {loading ? '⏳' : '📤'}
                </button>
              </div>
            </div>

            {/* 侧边面板 */}
            <div style={styles.sidePanel}>
              <TrendPanel />
              {userLocation && <MapView lat={userLocation.lat} lng={userLocation.lng} />}
            </div>
          </div>
        )}

        {activeTab === 'trends' && (
          <div style={styles.fullPanel}>
            <TrendPanel fullWidth />
          </div>
        )}

        {activeTab === 'map' && (
          <div style={styles.fullPanel}>
            {userLocation && <MapView lat={userLocation.lat} lng={userLocation.lng} fullSize />}
          </div>
        )}
      </main>
    </div>
  );
}

// ==================== 样式 ====================

const styles = {
  app: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    background: '#f0f4f8',
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '12px 24px',
    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    color: 'white',
  },
  title: { fontSize: 20, fontWeight: 700 },
  nav: { display: 'flex', gap: 8 },
  navBtn: {
    padding: '6px 16px',
    border: '1px solid rgba(255,255,255,0.3)',
    borderRadius: 20,
    background: 'transparent',
    color: 'white',
    cursor: 'pointer',
    fontSize: 14,
  },
  navBtnActive: {
    background: 'rgba(255,255,255,0.25)',
    borderColor: 'white',
  },
  main: { flex: 1, overflow: 'hidden' },
  chatLayout: {
    display: 'flex',
    height: '100%',
    gap: 16,
    padding: 16,
  },
  chatArea: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    background: 'white',
    borderRadius: 12,
    overflow: 'hidden',
    boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
  },
  messageList: {
    flex: 1,
    overflow: 'auto',
    padding: 20,
  },
  welcome: {
    textAlign: 'center',
    padding: 40,
    color: '#555',
    lineHeight: 2,
  },
  message: {
    marginBottom: 16,
    padding: '12px 16px',
    borderRadius: 12,
    maxWidth: '85%',
  },
  userMsg: {
    background: '#667eea',
    color: 'white',
    marginLeft: 'auto',
  },
  assistantMsg: {
    background: '#f5f5f5',
    color: '#333',
  },
  msgRole: {
    fontSize: 12,
    marginBottom: 4,
    opacity: 0.7,
  },
  msgContent: {
    fontSize: 15,
    lineHeight: 1.6,
    whiteSpace: 'pre-wrap',
  },
  poiCards: {
    display: 'flex',
    gap: 8,
    marginTop: 12,
    flexWrap: 'wrap',
  },
  poiCard: {
    background: 'white',
    borderRadius: 8,
    padding: 10,
    boxShadow: '0 1px 4px rgba(0,0,0,0.1)',
    minWidth: 150,
  },
  poiCat: {
    fontSize: 11,
    background: '#667eea',
    color: 'white',
    padding: '2px 6px',
    borderRadius: 10,
    marginLeft: 6,
  },
  poiExp: {
    fontSize: 12,
    color: '#666',
    marginTop: 4,
  },
  typing: {
    color: '#999',
    fontStyle: 'italic',
    padding: 8,
  },
  inputArea: {
    display: 'flex',
    padding: '12px 16px',
    borderTop: '1px solid #eee',
    gap: 8,
  },
  input: {
    flex: 1,
    padding: '10px 14px',
    border: '1px solid #ddd',
    borderRadius: 8,
    fontSize: 14,
    resize: 'none',
    outline: 'none',
    fontFamily: 'inherit',
  },
  sendBtn: {
    width: 48,
    height: 48,
    border: 'none',
    borderRadius: 8,
    background: '#667eea',
    color: 'white',
    fontSize: 20,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  sidePanel: {
    width: 360,
    display: 'flex',
    flexDirection: 'column',
    gap: 16,
  },
  fullPanel: {
    height: '100%',
    padding: 16,
  },
};
