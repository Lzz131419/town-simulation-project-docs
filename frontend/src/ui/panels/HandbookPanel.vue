<template>
  <div v-if="agent && cat" class="stack">
    <section class="level box">
      <div class="lv">
        <b class="num">{{ agent.level }}</b><small>级</small>
      </div>
      <div class="grow">
        <div class="row between small">
          <span>经验 {{ agent.xp }}</span
          ><span class="faint">距下一级 {{ toNext }}</span>
        </div>
        <span class="meter lime"><i :style="{ width: pct + '%' }" /></span>
        <p class="small muted">
          声望 {{ agent.reputation }}<template v-if="agent.reputation >= 50">，在商行买东西有折扣</template>
        </p>
      </div>
    </section>

    <section>
      <h3>今天的作息</h3>
      <div class="day" role="img" aria-label="今天的作息">
        <span
          v-for="b in schedule"
          :key="b.from"
          :class="['blk', b.focus]"
          :style="{ flex: b.to - b.from }"
          :title="`${b.from}:00–${b.to}:00 ${b.label}`"
        >
          <em v-if="b.to - b.from >= 2">{{ b.label }}</em>
        </span>
        <i class="now" :style="{ left: (minute / 1440) * 100 + '%' }" />
      </div>
      <p class="small faint">托管时分身按这份作息安排；亲自操作时它只是参考。</p>
    </section>

    <section>
      <h3>徽章</h3>
      <ul class="badges">
        <li v-for="b in badges" :key="b.id" :class="{ got: b.got }" :title="b.description">
          <span class="badge"><Award v-if="b.got" :size="20" /><Lock v-else :size="16" /></span>
          <span class="nm">{{ b.name }}</span>
          <span class="small faint num">{{ b.got ? "已获得" : `${b.have}/${b.target}` }}</span>
        </li>
      </ul>
    </section>

    <section>
      <h3>今日委托（交付站）</h3>
      <ul class="reqs">
        <li v-for="r in requests" :key="r.id">
          <strong>{{ r.name }}</strong>
          <span class="small muted">{{ goods(r.inputs) }} → {{ r.reward }} 镇币</span>
          <span v-if="r.done" class="chip lime small-chip">已完成</span><span v-else />
        </li>
      </ul>
      <p class="small faint">每天最多 {{ cat.delivery_daily_limit }} 项，集市日酬劳加倍。</p>
    </section>

    <section class="box stack">
      <h3>从容生活</h3>
      <p class="small muted">
        小镇一天约 {{ cat.time.day_minutes ?? 30 }} 分钟。所有邻居共享同一个时钟，离开后分身继续生活，停服时世界暂停。
      </p>
      <label class="field"
        >画面细节
        <select aria-label="画面细节" :value="store.state.quality ?? autoQuality()" @change="changeQuality">
          <option value="high">细腻 · 阴影与柔光</option>
          <option value="medium">均衡 · 柔和阴影</option>
          <option value="low">轻巧 · 保留完整水乡</option>
        </select>
      </label>
      <p class="small faint">画质立即生效，不影响小镇时间和其他邻居。</p>
    </section>

    <section>
      <h3>账号</h3>
      <form class="pw box" @submit.prevent="changePassword">
        <label class="field"
          >原密码<input v-model="pw.old" type="password" autocomplete="current-password" required
        /></label>
        <label class="field"
          >新密码（至少 8 位）<input
            v-model="pw.new"
            type="password"
            autocomplete="new-password"
            minlength="8"
            required
        /></label>
        <button class="btn" type="submit">修改密码</button>
      </form>
    </section>
  </div>
</template>

<script setup lang="ts">
import { Award, Lock } from "lucide-vue-next";
import { computed, reactive } from "vue";
import { api, ApiError } from "../../state/api";
import { store } from "../../state/store";
import { autoQuality } from "../../world3d/Town3D";
import { goods } from "../format";

function changeQuality(e: Event): void {
  store.setQuality((e.target as HTMLSelectElement).value as "high" | "medium" | "low");
}

const agent = computed(() => store.myAgent);
const pw = reactive({ old: "", new: "" });

async function changePassword(): Promise<void> {
  try {
    await api.post("/api/me/password", { old: pw.old, new: pw.new });
    pw.old = pw.new = "";
    if (store.state.user) store.state.user.default_password = false;
    store.toast("密码已修改，下次登录请用新密码", "good");
  } catch (e) {
    store.toast((e as ApiError).message, "bad");
  }
}
const me = store.me;
const cat = computed(() => store.state.catalog);
const minute = computed(() => store.world.value?.minute ?? 0);
const divisor = computed(() => cat.value?.level_divisor ?? 40);
const nextXp = computed(() => divisor.value * (agent.value?.level ?? 1) ** 2);
const prevXp = computed(() => divisor.value * ((agent.value?.level ?? 1) - 1) ** 2);
const toNext = computed(() => Math.max(0, nextXp.value - (agent.value?.xp ?? 0)));
const pct = computed(() =>
  Math.min(100, (((agent.value?.xp ?? 0) - prevXp.value) / Math.max(1, nextXp.value - prevXp.value)) * 100),
);
const schedule = computed(() => me.value?.schedule ?? []);
const badges = computed(() =>
  (cat.value?.badges ?? []).map((b) => ({
    ...b,
    got: agent.value?.badges.includes(b.id) ?? false,
    have: me.value?.metrics[b.metric] ?? 0,
  })),
);
const requests = computed(() => {
  const c = cat.value;
  if (!c) return [];
  const today = store.world.value?.day ?? 0;
  const done = me.value && me.value.deliveries.day === today ? me.value.deliveries.items : [];
  return Object.entries(c.requests).map(([id, r]) => ({ id, ...r, done: done.includes(id) }));
});
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
  margin: 0;
}
h3 {
  margin-bottom: 8px;
  font-size: 15px;
}
.level {
  display: flex;
  gap: 16px;
  align-items: center;
  background: var(--surface-soft);
}
.lv {
  display: grid;
  place-items: center;
  align-content: center;
  flex: none;
  width: 72px;
  height: 72px;
  border: 1.5px solid var(--ink);
  border-radius: 18px;
  background: var(--lime);
  box-shadow: 3px 3px 0 var(--ink);
  transform: rotate(-3deg);
  line-height: 1;
}
.lv b {
  font-size: 32px;
  font-weight: 900;
  color: var(--ink);
}
.lv small {
  font-size: 12px;
  font-weight: 700;
}
.grow {
  flex: 1;
  display: grid;
  gap: 6px;
}
.day {
  position: relative;
  display: flex;
  height: 30px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  overflow: hidden;
  font-size: 11px;
  font-weight: 650;
}
.blk {
  display: grid;
  place-items: center;
  border-right: 1.5px solid var(--ink);
  color: var(--ink);
}
.blk:last-of-type {
  border-right: 0;
}
.blk em {
  font-style: normal;
  white-space: nowrap;
}
.blk.sleep {
  background: #3b4a6b;
  color: #fff;
}
.blk.work {
  background: var(--yellow);
}
.blk.social {
  background: var(--pink);
}
.blk.leisure {
  background: var(--lime);
}
.blk.home {
  background: var(--surface-muted);
}
.blk.trade {
  background: var(--blue);
}
.now {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 3px;
  margin-left: -1px;
  background: var(--red);
  box-shadow: 0 0 0 1px #fff;
}
.badges {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}
.badges li {
  display: grid;
  justify-items: center;
  gap: 3px;
  padding: 10px 4px 8px;
  border: 1.5px dashed var(--border-subtle);
  border-radius: var(--radius);
  text-align: center;
  font-size: var(--t-s);
  color: var(--faint);
}
.badges li.got {
  border: 1.5px solid var(--ink);
  box-shadow: 2px 2px 0 var(--ink);
  color: var(--ink);
}
.badge {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1.5px dashed var(--faint);
  border-radius: 50%;
  background: var(--surface-muted);
}
.got .badge {
  border: 1.5px solid var(--ink);
  background: var(--yellow);
  transform: rotate(-6deg);
}
.nm {
  font-weight: 700;
}
.reqs {
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1.5px solid var(--border-subtle);
  border-radius: var(--radius);
}
.reqs li {
  display: grid;
  grid-template-columns: 80px 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-bottom: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
}
.reqs li:last-child {
  border-bottom: 0;
}
.reqs strong {
  color: var(--ink);
}
.small-chip {
  padding: 0 7px;
  font-size: 11px;
}
.reqs + .small {
  margin-top: 6px;
  color: var(--faint);
}
.pw {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
  align-items: end;
}
</style>
