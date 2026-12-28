// 星星充电 systemInfo 净化：删除弹窗/广告相关字段
const BAD = ["popup", "advert", "banner", "splash", "popwindow", "pop_window", "dialogad"];
function clean(node) {
  if (Array.isArray(node)) { node.forEach(clean); return; }
  if (node && typeof node === "object") {
    for (const k of Object.keys(node)) {
      if (BAD.some((b) => k.toLowerCase().includes(b))) delete node[k];
      else clean(node[k]);
    }
  }
}
try {
  const obj = JSON.parse($response.body);
  clean(obj);
  $done({ body: JSON.stringify(obj) });
} catch (e) { $done({}); }
