<template>
  <div v-if="w && cat">
    <PanelTabs
      v-model="tab"
      :tabs="[
        { id: 'shop', label: '商行' },
        { id: 'book', label: '邻里挂单', badge: myOrders.length },
        { id: 'chart', label: '行情' },
      ]"
    />

    <section v-if="tab === 'shop'" class="stack">
      <p class="muted small">
        在河畔集市与商行买卖（需要走过去）。商行收购价随库存和公库余钱浮动<template v-if="w.market.liquidity < 1"
          >，公库吃紧，今天只按 {{ Math.round(w.market.liquidity * 100) }}% 收购</template
        >。
        <template v-if="w.market_day.active">今天是集市日，卖价上浮。</template>
      </p>
      <table class="shop">
        <thead>
          <tr>
            <th>物资</th>
            <th class="r">库存</th>
            <th class="r">买</th>
            <th class="r">卖</th>
            <th class="r">我有</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="it in items" :key="it.id">
            <td class="nm">
              <ItemGlyph :id="it.id" />{{ it.name }}<span v-if="it.mod" class="chip pink deal">优惠</span>
            </td>
            <td class="r num">{{ it.stock }}</td>
            <td class="r num">{{ it.buy }}</td>
            <td class="r num">{{ it.sell }}</td>
            <td class="r num">{{ it.mine || "" }}</td>
            <td class="ops">
              <input
                v-model.number="amount[it.id]"
                class="input n"
                type="number"
                min="1"
                max="10"
                placeholder="1"
                :aria-label="`${it.name}数量`"
              />
              <button class="btn small primary" :disabled="!it.stock" @click="trade('buy', it.id)">买</button>
              <button class="btn small" :disabled="!it.mine" @click="trade('sell', it.id)">卖</button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-else-if="tab === 'book'" class="stack">
      <p class="muted small">
        挂单不用跑腿：买单先押镇币，卖单先押货物，价格合适就自动成交，一天后没成交会退回。成交时卖方交
        {{ w.params.market_tax_pct }}% 交易税<template v-if="w.market_day.active">（集市日免税）</template>。
      </p>
      <form class="order box" @submit.prevent="post">
        <div class="side seg" role="radiogroup" aria-label="买还是卖">
          <button
            type="button"
            role="radio"
            :aria-checked="form.side === 'bid'"
            :class="{ on: form.side === 'bid' }"
            @click="form.side = 'bid'"
          >
            求购
          </button>
          <button
            type="button"
            role="radio"
            :aria-checked="form.side === 'ask'"
            :class="{ on: form.side === 'ask' }"
            @click="form.side = 'ask'"
          >
            出售
          </button>
        </div>
        <label class="field"
          >物资
          <select v-model="form.item">
            <option v-for="it in items" :key="it.id" :value="it.id">{{ it.name }}</option>
          </select>
        </label>
        <label class="field"
          >单价<input v-model.number="form.price" type="number" :min="cat.book.min_price" :max="cat.book.max_price"
        /></label>
        <label class="field"
          >数量<input v-model.number="form.qty" type="number" min="1" :max="cat.book.max_quantity"
        /></label>
        <button class="btn primary" type="submit" :disabled="posting">挂单</button>
      </form>
      <p class="hint small">
        商行参考：买 {{ quote.buy }}，卖 {{ quote.sell }}。{{
          form.side === "bid" ? `需押 ${form.price * form.qty} 镇币` : `需押 ${form.qty} 份货物`
        }}
      </p>
      <div v-if="!orders.length" class="empty">还没有人挂单，挂第一笔试试</div>
      <ul v-else class="orders">
        <li v-for="o in orders" :key="o.id" :class="o.side">
          <span class="tag">{{ o.side === "bid" ? "收" : "售" }}</span>
          <span class="what"
            ><ItemGlyph :id="o.item" />{{ itemName(o.item) }} <b class="num">×{{ o.remaining }}</b></span
          >
          <span class="num price">{{ o.price }} 镇币</span>
          <span class="faint small">{{ agentName(o.aid) }}</span>
          <button v-if="o.aid === uid" class="btn small" @click="cancel(o.id)">撤单</button>
          <button v-else-if="o.side === 'ask'" class="btn small primary" @click="take(o, 'bid')">买下</button>
          <button v-else class="btn small" :disabled="!mineOf(o.item)" @click="take(o, 'ask')">卖给他</button>
        </li>
      </ul>
    </section>

    <section v-else class="stack">
      <p class="muted small">昨天与今天的价格（开、收、最高、最低），柱子越宽成交越多。</p>
      <ul class="chart">
        <li v-for="c in candles" :key="c.id">
          <span class="nm">{{ c.name }}</span>
          <svg viewBox="0 0 120 28" class="spark" :aria-label="`${c.name}：昨收${c.y?.c ?? '-'}，今收${c.t?.c ?? '-'}`">
            <template v-for="(k, i) in [c.y, c.t]" :key="i">
              <g v-if="k" :transform="`translate(${30 + i * 50},0)`">
                <line :y1="yOf(k.h, c)" :y2="yOf(k.l, c)" x1="0" x2="0" class="wick" />
                <rect
                  :x="-Math.min(14, 4 + k.v / 2)"
                  :width="Math.min(28, 8 + k.v)"
                  :y="Math.min(yOf(k.o, c), yOf(k.c, c))"
                  :height="Math.max(2, Math.abs(yOf(k.o, c) - yOf(k.c, c)))"
                  :class="k.c >= k.o ? 'up' : 'down'"
                />
              </g>
            </template>
          </svg>
          <span class="num delta" :class="{ up: c.delta > 0, down: c.delta < 0 }"
            >{{ c.delta > 0 ? "+" : "" }}{{ c.delta }}</span
          >
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { store } from "../../state/store";
import { qty } from "../../state/types";
import type { Candle, Order } from "../../state/types";
import { agentName, itemName } from "../format";
import ItemGlyph from "../ItemGlyph.vue";
import PanelTabs from "./PanelTabs.vue";

const tab = ref("shop");
const w = store.world;
const cat = computed(() => store.state.catalog);
const uid = computed(() => store.state.user?.id ?? "");
const amount = reactive<Record<string, number>>({});
const form = reactive({ side: "bid" as "bid" | "ask", item: "bread", price: 4, qty: 2 });

function mineOf(item: string): number {
  return store.myAgent ? qty(store.myAgent.inventory, item) : 0;
}

const items = computed(() => {
  const world = w.value;
  const c = cat.value;
  if (!world || !c) return [];
  return Object.keys(c.items)
    .filter((id) => id !== "spoiled")
    .map((id) => ({
      id,
      name: c.items[id].name,
      icon: c.items[id].icon,
      stock: world.market.stock[id] ?? 0,
      buy: world.market.quotes[id]?.buy ?? 0,
      sell: world.market.quotes[id]?.sell ?? 0,
      mine: mineOf(id),
      mod: !!world.market.mods[id],
    }));
});
const quote = computed(() => w.value?.market.quotes[form.item] ?? { buy: 0, sell: 0 });
watch(
  () => [form.item, form.side],
  () => {
    form.price = form.side === "bid" ? Math.max(1, quote.value.sell + 1) : Math.max(1, quote.value.buy - 1);
  },
);
const orders = computed(() =>
  [...(w.value?.book.orders ?? [])].sort((a, b) => a.item.localeCompare(b.item) || a.price - b.price),
);
const myOrders = computed(() => orders.value.filter((o) => o.aid === uid.value));

const candles = computed(() => {
  const world = w.value;
  const c = cat.value;
  if (!world || !c) return [];
  return Object.keys(c.items)
    .filter((id) => id !== "spoiled")
    .map((id) => {
      const y: Candle | undefined = world.market.yesterday[id];
      const t: Candle | undefined = world.market.today[id];
      const vals = [y, t].filter(Boolean).flatMap((k) => [k!.h, k!.l]);
      const lo = vals.length ? Math.min(...vals) : 0;
      const hi = vals.length ? Math.max(...vals) : 1;
      const last = t?.c ?? y?.c ?? 0;
      return { id, name: c.items[id].name, y, t, lo, hi, delta: y && t ? t.c - y.c : 0, last };
    })
    .filter((x) => x.y || x.t);
});
function yOf(v: number, c: { lo: number; hi: number }): number {
  const span = Math.max(1, c.hi - c.lo);
  return 24 - ((v - c.lo) / span) * 20;
}

function trade(kind: "buy" | "sell", item: string): void {
  const n = Math.max(1, Math.min(10, amount[item] || 1));
  void store.act({ type: kind, item, qty: n }, `已出发去集市${kind === "buy" ? "买" : "卖"}${itemName(item)}`);
}
const posting = ref(false);
async function post(): Promise<void> {
  if (posting.value) return;
  posting.value = true;
  try {
    await store.command(
      { type: "book.post", side: form.side, item: form.item, price: form.price, qty: form.qty },
      "挂单已挂出",
    );
  } finally {
    posting.value = false;
  }
}
function cancel(id: number): void {
  void store.command({ type: "book.cancel", order: id }, "挂单已撤回");
}
function take(o: Order, side: "bid" | "ask"): void {
  const n = side === "ask" ? Math.min(o.remaining, mineOf(o.item)) : o.remaining;
  void store.command({ type: "book.post", side, item: o.item, price: o.price, qty: n }, "成交了");
}
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
  margin: 0;
}
.shop {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  border: 1.5px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  font-size: var(--t-s);
}
.shop th {
  text-align: left;
  font-weight: 700;
  font-size: var(--t-xs);
  color: var(--muted);
  padding: 8px 6px;
  background: var(--surface-muted);
  border-bottom: 1.5px solid var(--border);
}
.shop td {
  padding: 7px 6px;
  border-bottom: 1.5px solid var(--border-subtle);
}
.shop tr:last-child td {
  border-bottom: 0;
}
.shop tbody tr:hover td {
  background: var(--surface-soft);
}
.nm {
  font-weight: 650;
  color: var(--ink);
  white-space: nowrap;
}
.deal {
  margin-left: 4px;
  padding: 0 6px;
  font-size: 11px;
}
.r {
  text-align: right;
}
.ops {
  display: flex;
  gap: 4px;
  justify-content: flex-end;
}
.ops .btn {
  min-height: 28px;
  padding: 0 9px;
}
.n {
  width: 44px;
  min-height: 28px;
  padding: 0 4px;
}
.order {
  display: grid;
  grid-template-columns: auto 1fr 72px 60px auto;
  gap: 8px;
  align-items: end;
}
.seg {
  display: grid;
  align-self: end;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  overflow: hidden;
  background: var(--surface);
}
.seg button {
  border: 0;
  background: transparent;
  padding: 3px 12px;
  cursor: pointer;
  font: 650 var(--t-s) var(--sans);
  color: var(--muted);
}
.seg button + button {
  border-top: 1.5px solid var(--ink);
}
.seg button.on {
  background: var(--lime);
  color: var(--ink);
}
.hint {
  padding: 6px 10px;
  border-radius: 9px;
  background: var(--surface-muted);
  color: var(--muted);
}
.orders {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.orders li {
  display: grid;
  grid-template-columns: 28px 1fr auto auto auto;
  gap: 8px;
  align-items: center;
  padding: 8px 10px;
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
  font-size: var(--t-s);
}
.what {
  display: flex;
  align-items: center;
  color: var(--ink);
}
.what b {
  margin-left: 4px;
}
.tag {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  color: var(--ink);
  font: 800 12px var(--sans);
}
.bid .tag {
  background: var(--blue);
}
.ask .tag {
  background: var(--yellow);
}
.price {
  font-weight: 800;
  color: var(--ink);
}
.chart {
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1.5px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}
.chart li {
  display: grid;
  grid-template-columns: 70px 1fr 48px;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-bottom: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
}
.chart li:last-child {
  border-bottom: 0;
}
.chart .nm {
  font-weight: 650;
}
.spark {
  width: 100%;
  height: 30px;
}
.wick {
  stroke: var(--ink);
  stroke-width: 1.5;
}
rect {
  stroke: var(--ink);
  stroke-width: 1.2;
}
rect.up {
  fill: var(--lime);
}
rect.down {
  fill: var(--pink);
}
.delta {
  justify-self: end;
  padding: 0 7px;
  border-radius: 999px;
  font-weight: 700;
  color: var(--muted);
}
.delta.up {
  background: var(--lime);
  color: var(--ink);
}
.delta.down {
  background: var(--pink);
  color: var(--ink);
}
</style>
