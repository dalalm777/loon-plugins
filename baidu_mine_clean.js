// 百度地图「我的」页增强净化（包含原版净化逻辑 + 推广模块关键词过滤）
const KEYWORDS = ["天天领钱", "出行保", "借钱", "极速借款", "星光伙伴", "星星福利社", "立即赚钱", "免费领取", "最高可借", "最高保额"];
const BAD_KEYS = new Set(["gold", "finance", "new_user_act", "new_user_entrance", "corner_marks", "finance_card", "loan", "insurance", "borrow", "credit", "car", "recommend_car", "gas_station", "charge_station", "parking", "truck", "voice", "voice_card", "caricon", "sport_card", "street_view_card"]);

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
    const d = obj && obj.data;
    if (d && typeof d === "object") {
      if ("gold_coin_card" in d) d.gold_coin_card = { coin: null, money: null, card_data: [] };
      if (d.avatar_data) {
        d.avatar_data.display_bubble = 0;
        d.avatar_data.bubble_status = 0;
      }
      if (Array.isArray(d.oil_price)) d.oil_price = [];
      if (Array.isArray(d.card_list)) {
        const bad = new Set(["gold", "car", "voice", "ugc"]);
        d.card_list = d.card_list.filter((x) => !bad.has(String(x)));
      }
    }
    clean(obj);
    $done({ body: JSON.stringify(obj) });
  } else {
    $done({});
  }
} catch (e) {
  $done({});
}
