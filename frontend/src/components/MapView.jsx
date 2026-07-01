/**
 * 高德地图可视化组件
 * 展示用户位置 + 周边 POI + 人流热力
 */
import React, { useEffect, useRef } from 'react';

export default function MapView({ lat, lng, pois = [], fullSize = false }) {
  const mapContainer = useRef(null);
  const mapInstance = useRef(null);

  useEffect(() => {
    if (!lat || !lng) return;

    // 加载高德地图
    const loadMap = () => {
      if (!window.AMap) {
        // 异步加载
        const script = document.createElement('script');
        script.src = 'https://webapi.amap.com/maps?v=2.0&key=YOUR_AMAP_JS_KEY';
        script.onload = initMap;
        document.head.appendChild(script);
      } else {
        initMap();
      }
    };

    const initMap = () => {
      if (!mapContainer.current || mapInstance.current) return;

      mapInstance.current = new window.AMap.Map(mapContainer.current, {
        zoom: 13,
        center: [lng, lat],
        resizeEnable: true,
      });

      // 用户位置标记
      new window.AMap.Marker({
        position: [lng, lat],
        icon: new window.AMap.Icon({
          size: new window.AMap.Size(24, 24),
          image: 'https://webapi.amap.com/theme/v1.3/markers/n/mark_b.png',
          imageSize: new window.AMap.Size(24, 24),
        }),
        title: '我的位置',
      }).addTo(mapInstance.current);

      // POI 标记
      pois.forEach((poi) => {
        if (poi.lat && poi.lng) {
          new window.AMap.Marker({
            position: [poi.lng, poi.lat],
            title: poi.name || '',
          }).addTo(mapInstance.current);
        }
      });
    };

    loadMap();

    return () => {
      if (mapInstance.current) {
        mapInstance.current.destroy();
        mapInstance.current = null;
      }
    };
  }, [lat, lng]);

  return (
    <div
      ref={mapContainer}
      style={{
        width: '100%',
        height: fullSize ? '100%' : 300,
        borderRadius: 12,
        background: '#e8e8e8',
      }}
    >
      {!window.AMap && (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          height: '100%',
          color: '#999',
          fontSize: 14,
        }}>
          地图加载中...
        </div>
      )}
    </div>
  );
}
