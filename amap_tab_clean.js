// 高德底栏净化：尝试移除 AI（长按说话）与探索标签的云控配置
const BAD = ["长按说话", "ai_tab", "aiTab", "explore_tab", "exploreTab", "discovery_tab"];

function isBad(node) {
  if (!node || typeof node !== "object") return false;
  try {
    const s = JSON.stringify(node);
    if (s.length > 2000) return false;
    return BAD.some((k) => s.includes(k));
  } catch (e) {
    return false;
  }
}

function clean(node) {
  if (Array.isArray(node)) {
    for (let i = node.length - 1; i >= 0; i--) {
      if (isBad(node[i])) node.splice(i, 1);
      else clean(node[i]);
    }
  } else if (node && typeof node === "object") {
    for (const k of Object.keys(node)) {
      if (node[k] && typeof node[k] === "object") clean(node[k]);
    }
  }
}

try {
  const body = $response.body;
  if (body && body.trim().startsWith("{")) {
    const obj = JSON.parse(body);
    clean(obj);
    $done({ body: JSON.stringify(obj) });
  } else {
    $done({});
  }
} catch (e) {
  $done({});
}
