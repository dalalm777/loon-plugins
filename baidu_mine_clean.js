// 百度地图「我的」页增强净化：移除天天领钱/出行保/借钱/星光伙伴/星星福利社等推广模块
const KEYWORDS = ["天天领钱", "出行保", "借钱", "极速借款", "星光伙伴", "星星福利社", "立即赚钱", "免费领取", "最高可借", "最高保额"];
const BAD_KEYS = new Set(["gold", "finance", "gold_coin_card", "new_user_act", "new_user_entrance", "corner_marks", "finance_card", "loan", "insurance", "borrow", "credit"]);

function isBad(node) {
  if (!node || typeof node !== "object") return false;
  try {
    const s = JSON.stringify(node);
    return KEYWORDS.some((k) => s.includes(k));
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
      if (BAD_KEYS.has(k)) {
        node[k] = null;
      } else if (node[k] && typeof node[k] === "object") {
        clean(node[k]);
      }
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
