// SPDX-License-Identifier: MIT
// Starborn's Archive (2026), see LICENSE and README.md. Adapted to a pure offline entry point.
function jointCoin(snapshot, catalog) {
	"use strict";
	const n = catalog[1];
	const h = (() => {
		let n = new Set(catalog[1].W);
		function l(e, { marketPrices: t = {}, manualPrices: i = {}, basePrices: r = {}, saleBonus35: a = !1 } = {}) {
			let s = i?.[e];
			if (Number.isFinite(s) && s >= 0) return {
				price: s,
				basePrice: s,
				source: "manual"
			};
			let o = t?.[e];
			if (Number.isFinite(o) && o >= 0) return {
				price: o,
				basePrice: o,
				source: "market"
			};
			let d = r?.[e];
			if (!Number.isFinite(d) || d <= 0) return {
				price: 0,
				basePrice: 0,
				source: "none"
			};
			let u = a && !n.has(e);
			return {
				price: u ? 1.35 * d : d,
				basePrice: d,
				source: u ? "base-plus-35" : "base"
			};
		}
		;
		return { x7: l };
	})();
	const b = (() => {
		function s(e, t, a, { maxPivots: r = 1e4, keepFeasible: l = !1, stabilize: o = !1 } = {}) {
			let i = t.length, n = a.length, u = o ? 1e-8 : 1e-9;
			if (e.length !== i || e.some((e) => e.length !== n || e.some((e) => !Number.isFinite(e))) || t.some((e) => !Number.isFinite(e)) || a.some((e) => !Number.isFinite(e))) return { status: "invalid" };
			if (!n) return t.every((e) => e >= -u) ? {
				status: "optimal",
				value: 0,
				x: []
			} : { status: "infeasible" };
			let m = Array.from({ length: i }, (e, t) => n + t), f = Array.from({ length: n }, (e, t) => t);
			f.push(-1);
			let h = Array.from({ length: i + 2 }, () => new Float64Array(n + 2));
			for (let a = 0; a < i; a++) {
				for (let t = 0; t < n; t++) h[a][t] = e[a][t];
				h[a][n] = -1, h[a][n + 1] = t[a];
			}
			for (let e = 0; e < n; e++) h[i][e] = -a[e];
			h[i + 1][n] = 1;
			let c = 0;
			function b(e, t) {
				let a = h[e], s = 1 / a[t];
				for (let r = 0; r < i + 2; r++) {
					let l = h[r], o = l[t];
					if (r !== e && 0 !== o) {
						for (let e = 0; e < t; e++) l[e] -= a[e] * o * s;
						for (let e = t + 1; e < n + 2; e++) l[e] -= a[e] * o * s;
						l[t] = -o * s;
					}
				}
				for (let e = 0; e < n + 2; e++) e !== t && (a[e] *= s);
				a[t] = s, [m[e], f[t]] = [f[t], m[e]], c++;
			}
			function p(e) {
				let t = 1 === e ? i + 1 : i, a = 0, s = h[t][n + 1], p = !1;
				for (; c < r;) {
					let r = -1, c = l && (a >= 32 || p);
					o && c && (p = !0);
					for (let a = 0; a <= n; a++) (2 !== e || -1 !== f[a]) && (!c || !(h[t][a] >= -u)) && (-1 === r || (c ? f[a] < f[r] : h[t][a] < h[t][r] - u || Math.abs(h[t][a] - h[t][r]) <= u && f[a] < f[r])) && (r = a);
					if (r < 0 || h[t][r] >= -u) return "optimal";
					let d = -1;
					for (let e = 0; e < i; e++) {
						if (h[e][r] <= u) continue;
						let t = h[e][n + 1] / h[e][r], a = d < 0 ? 1 / 0 : h[d][n + 1] / h[d][r];
						(d < 0 || t < a - u || Math.abs(t - a) <= u && m[e] < m[d]) && (d = e);
					}
					if (d < 0) return "unbounded";
					b(d, r), Math.abs(s - h[t][n + 1]) <= u ? a++ : (a = 0, s = h[t][n + 1]);
				}
				return "iteration-limit";
			}
			let d = -1;
			for (let e = 0; e < i; e++) (d < 0 || h[e][n + 1] < h[d][n + 1]) && (d = e);
			if (d >= 0 && h[d][n + 1] < -u) {
				b(d, n);
				let e = p(1);
				if ("optimal" !== e) return { status: e };
				if (Math.abs(h[i + 1][n + 1]) > u) return { status: "infeasible" };
				for (let e = 0; e < i; e++) if (-1 === m[e]) {
					let t = -1;
					for (let a = 0; a <= n; a++) Math.abs(h[e][a]) > u && (t < 0 || f[a] < f[t]) && (t = a);
					t >= 0 && b(e, t);
				}
			}
			let v = p(2);
			if ("optimal" !== v && !(l && "iteration-limit" === v)) return { status: v };
			let y = Array(n).fill(0);
			for (let e = 0; e < i; e++) m[e] >= 0 && m[e] < n && (y[m[e]] = Math.max(0, h[e][n + 1]));
			return e.some((e, a) => e.reduce((e, t, a) => e + t * y[a], 0) > t[a] + 1e-6 * Math.max(1, Math.abs(t[a]))) ? { status: "numerical-error" } : {
				status: "optimal" === v ? "optimal" : "feasible",
				value: "optimal" === v ? h[i][n + 1] : a.reduce((e, t, a) => e + t * y[a], 0),
				x: y,
				pivots: c
			};
		}
		;
		return { y: s };
	})();
	let l = {
		1013: "作物成熟时间",
		1023: "浇水后作物成熟时间",
		1040: "提升种子品阶概率",
		1041: "惊喜产出触发概率",
		1043: "生长时间减半概率",
		1048: "已种植作物的成熟时间",
		2001: "采集时间减免",
		2004: "产物翻倍概率",
		2011: "加工时间减免",
		2013: "返还原材料概率",
		4001: "孵化时间固定减免",
		5001: "饱食消耗减免"
	};
	function r(e, t) {
		return t.filter(({ id: t }) => t !== e.buffId && ("hatching" !== e.id || "4001" !== t) && Object.hasOwn(l, t)).map((e) => ({
			...e,
			label: l[e.id]
		}));
	}
	function a(e, t) {
		return e.effects.filter((e) => {
			let i;
			return !(i = e.conditions.map(([e, i]) => !i || t[e] === i)).length || (1 === e.conditionLogic ? i.every(Boolean) : i.some(Boolean));
		});
	}
	function s(e, t) {
		let i = e.requiredPlayerLevel ?? 0;
		return 0 === i || Number.isInteger(t) && t >= i;
	}
	let o = (e, t) => (1 - e) * (1 - t);
	function d(e, { growth: t, growRatio: i = 1 }) {
		if (!t) return Math.max(1, Math.floor(e * i));
		let [l, r, a, s] = t, o = (e, t) => Math.floor(e * (1e4 - Math.round(1e4 * t)) / 1e4);
		return Math.max(1, (n._[e] ?? [e]).reduce((e, t) => e + o(o(o(t, a + s), r), l), 0));
	}
	function u(e, t, i, n, l = !0) {
		let r = e.hatching, s = e.scores.find((e) => e.id === t);
		if (!r || !s || !Number.isFinite(s.EggTimeReduct)) return null;
		let o = s.EggTimeReduct / 1e4, d = [], c = [], f = {}, p = {};
		for (let t of n) {
			if (!l && t.laborId) {
				c.push(t);
				continue;
			}
			let n = a(t, i);
			if (!n.length) {
				c.push(t);
				continue;
			}
			d.push(t);
			let r = "worldBuilding" === t.sourceKind ? p : f;
			for (let t of n) {
				let i = e.buffs[t.buffId];
				if (!i || !t.params.length) continue;
				if (["4001", "4002"].includes(t.buffId) && 3 !== i.algorithm) throw Error("孵化Buff合成方式已变化，需重新核对客户端");
				let n = Math.fround(t.params[0] / (2 === i.type ? 1e4 : 1));
				r[t.buffId] = Math.fround((r[t.buffId] || 0) + n);
			}
		}
		let m = Math.fround((f["4002"] || 0) + (p["4002"] || 0)), y = Math.fround((f["4001"] || 0) + (p["4001"] || 0)), h = r.baseSeconds, b = Math.fround(h - Math.fround(h * Math.fround(s.EggTimeReduct / 1e4))), g = l ? (h - b) / h : 0, I = m + g, S = h * (1 - I) - y, k = Math.max(r.minimumSeconds, Math.floor(S));
		return {
			baseSeconds: h,
			minimumSeconds: r.minimumSeconds,
			finalSeconds: k,
			beforeFloor: S,
			secondsSaved: h - k,
			percentReduction: m,
			scoreReduction: g,
			fixedSeconds: y,
			combined: I,
			baseEfficiency: o < 1 ? 1 / (1 - o) - 1 : null,
			percentEfficiency: I < 1 ? 1 / (1 - I) - 1 : null,
			efficiency: h / k - 1,
			active: d,
			ignored: c,
			effects: [...new Set([...Object.keys(f), ...Object.keys(p)])].map((e) => ({
				id: e,
				value: Math.fround((f[e] || 0) + (p[e] || 0)),
				raw: []
			}))
		};
	}
	function c(e, t, i, n, l, r = null) {
		let s = "hatching" === i.id ? "hatching" : "time" !== i.mode ? "probability" : "2302423" !== e.sourcePackageVersion && ("watering" === i.id || /^(production|collection)-/.test(i.id)) ? "layered" : "additive";
		if ("hatching" === s) return null;
		let d = 0 === t ? 0 : e.scores.find((e) => e.id === t)?.[i.field];
		if (!Number.isFinite(d)) return null;
		let u = d / 1e4, f = new Map(), p = [], m = [];
		for (let t of l) {
			let i = a(t, n);
			if (!i.length) {
				m.push(t);
				continue;
			}
			for (let n of (p.push(t), i)) {
				let t = e.buffs[n.buffId];
				t && n.params.length && (f.has(n.buffId) || f.set(n.buffId, []), f.get(n.buffId).push(n.params[0] / (2 === t.type ? 1e4 : 1)));
			}
		}
		let y = (t) => {
			var i, n;
			return f.has(t) ? (i = f.get(t), 3 === (n = e.buffs[t]?.algorithm) ? i.reduce((e, t) => e + t, 0) : 5 === n ? i.reduce((e, t) => (1 + e) * (1 + t) - 1, 0) : 6 === n ? 1 - i.reduce((e, t) => e * (1 - t), 1) : 7 === n ? i.length ? Math.min(...i) : 0 : null) : 0;
		}, h = y(i.buffId);
		if (null === h) return {
			model: s,
			reduction: u,
			active: p,
			ignored: m,
			unsupported: !0
		};
		let b = 1 - u, g = 1 - h, I = "probability" !== s, S = "layered" === s ? o(u, h) : I ? 1 - u - h : null, k = b > 0 && ("layered" !== s || g > 0) && S > 0 ? S : null, x = I && null !== S ? 1 - S : u + h, v = I ? b > 0 ? 1 / b - 1 : null : u, P = i.id.startsWith("collection-") ? y("2004") ?? 0 : 0, w = "watering" === i.id ? y("1043") ?? 0 : 0, M = Number.isFinite(r) && r > 0, N = null !== k && M ? r * k : null, q = e.limits.productionSeconds, A = null;
		if (i.id.startsWith("production-") && M && Number.isFinite(q)) {
			let e = Math.fround, t = e(r), i = e(t - e(t * e(u))), n = e(e(t - i) / t);
			A = Math.floor(Math.max(q, "layered" === s ? e(e(t * e(1 - e(h))) * e(1 - n)) : r * S));
		}
		let O = null !== A ? A / r : k;
		return {
			model: s,
			reduction: u,
			extras: h,
			combined: x,
			baseEfficiency: v,
			efficiency: null !== O ? (1 + P) / O - 1 : null,
			timeRatio: O,
			nominalRatio: k,
			beforeRoundingSeconds: N,
			effectiveSeconds: A,
			double: P,
			halfTimeChance: w,
			active: p,
			ignored: m,
			effects: [...f].map(([e, t]) => ({
				id: e,
				value: y(e),
				raw: t
			}))
		};
	}
	let f = {
		130111: "13006101",
		130121: "13007101",
		130131: "13008101"
	};
	function p(e, t, i = {}, n = 1) {
		let l = e.facilities.find((e) => e.id === t);
		if (!l) return null;
		let r = {
			...l.profile.conditions,
			2036: f[l.id] ?? `${l.id}01`
		}, o = e.workers.find((e) => e.id === i.workerId && e.labor.some((e) => e.id === l.laborId)), d = !!o && !1 !== i.working && !1 !== i.enabled, u = d ? Math.max(1, Math.min(100, Math.floor(Number(i.score) || o.labor.find((e) => e.id === l.laborId).min))) : 0, m = e.production.talents.find((e) => e.id === i.talentId && e.laborId === l.laborId && o?.talentGroups.some((t) => t.id === e.groupId && e.level >= t.min && e.level <= t.max)), y = (e) => s(e, n) || (i.observedTechnologyIds || []).includes(e.id), h = e.technology.filter((e) => (i.technologyIds || []).includes(e.id) && y(e)), b = e.technology.filter((e) => (i.technologyIds || []).includes(e.id) && !y(e)), g = e.world.filter((e) => l.worldIds.includes(e.id) && (i.worldIds || []).includes(e.id)), I = new Map();
		for (let e of l.products) I.set(e.id, {
			...e,
			origin: "base",
			worldId: ""
		});
		for (let e of g) for (let t of e.entries) if (t.products.length && a(t, r).length) for (let i of t.products) I.has(i.id) || I.set(i.id, {
			...i,
			origin: t.kind,
			worldId: e.id
		});
		for (let e of h) if (a(e, r).length) for (let t of e.products || []) I.has(t.id) || I.set(t.id, {
			...t,
			origin: "technology",
			worldId: e.id
		});
		let S = [...d && m ? [m] : [], ...h], k = Math.max(0, Math.min(24, Number(i.hoursPerDay ?? 24))), x = !1 !== i.enabled && (!l.needsWorker || d) && k > 0, v = new Map(), P = new Set();
		for (let t of I.values()) {
			let i = {
				...r,
				2024: t.element
			}, n = c(e.production, u, l.profile, i, S), s = function(e, t, i) {
				let n = e.seconds * t?.nominalRatio;
				if (!(n > 0) || !Number.isFinite(n)) return null;
				let l = e.quantity * e.probability * (1 + (t.double ?? 0)), r = Math.floor(i / n);
				return {
					intervalSeconds: n,
					completeBatches: r,
					expectedPerBatch: l,
					perDay: i / n * l,
					wholeBatchPerDay: r * l
				};
			}(t, n, x ? 3600 * k : 0), o = n?.efficiency == null ? null : 1 + n.efficiency, d = v.get(t.key) || {
				key: t.key,
				basePerDay: 0,
				worldPerDay: 0,
				technologyPerDay: 0,
				perDay: 0,
				wholeBatchPerDay: 0,
				sources: [],
				unsupported: !1
			};
			for (let e of (d["base" === t.origin ? "basePerDay" : "technology" === t.origin ? "technologyPerDay" : "worldPerDay"] += t.perDay, d.perDay += s?.perDay ?? 0, d.wholeBatchPerDay += s?.wholeBatchPerDay ?? 0, d.sources.push({
				...t,
				multiplier: o,
				output: s
			}), s || (d.unsupported = !0), v.set(t.key, d), S)) (a(e, i).some((e) => [l.profile.buffId, "2004"].includes(e.buffId)) || (e.products || []).some((e) => I.has(e.id))) && P.add(e.id);
		}
		let w = Object.fromEntries([...v].map(([e, t]) => [e, t.perDay / 86400])), M = [];
		return l.needsWorker && !d && M.push("未派驻符合工种的奇波，当前不计采集产出。"), !1 === i.enabled && M.push("设施未启用。"), k || M.push("每日有效采集时长为0。"), {
			facilityId: t,
			facility: l,
			worker: o,
			score: u,
			working: d,
			active: x,
			hours: k,
			selectedWorld: g.map((e) => e.id),
			rows: [...v.values()],
			rates: w,
			ignored: S.filter((e) => !P.has(e.id)).map((e) => ({
				id: e.id,
				name: e.name,
				description: e.description
			})),
			locked: b.map((e) => ({
				id: e.id,
				name: e.name,
				requiredPlayerLevel: e.requiredPlayerLevel
			})),
			notes: M
		};
	}
	let m = new Map([
		[1, {
			min: 0,
			max: 0
		}],
		[2, {
			min: 2,
			max: 3
		}],
		[3, {
			min: 9,
			max: 11
		}],
		[4, {
			min: 15,
			max: 18
		}]
	]);
	function y({ min: e, max: t }, i = 1) {
		let n = m.get(!Number.isInteger(i) || i < 1 || i > 7 ? null : Math.min(i, 4));
		return n ? e === t ? {
			min: e,
			max: t
		} : {
			min: e + n.min,
			max: t + n.max
		} : null;
	}
	Object.freeze([...m.keys()]);
	let g = catalog[0], I = (e, t, i) => {
		e[t] = (e[t] || 0) + i;
	};
	function S(e, t, i, n = 72) {
		let l = new Map(), r = [], a = !1;
		for (let i of e) {
			if (!i.group || !t[i.group]?.scored.length || !i.tier) {
				r.push(i);
				continue;
			}
			l.has(i.group) || l.set(i.group, new Map()), l.get(i.group).set(i.tier, i), r.push(i);
		}
		for (let [e, s] of l) {
			let l = ("function" == typeof n ? n(e) : n) ?? 72, { scored: o, fixed: d } = t[e], u = o.reduce((e, t) => e + t.quantity, 0), c = {};
			for (let { quantity: e, items: t } of d) I(c, t[1] ?? Object.values(t)[0], e);
			if (Object.entries(c).some(([e, t]) => i(e) < t)) continue;
			let f = o.map((e) => (function({ quantity: e, items: t }, i) {
				return Object.entries(t).filter(([, t]) => i(t) >= e).map(([t, i]) => ({
					score: e * Number(t),
					used: { [i]: e }
				})).sort((e, t) => e.score - t.score);
			})(e, i));
			if (f.some((e) => !e.length)) continue;
			let p = new Set([...s.values()].map((e) => k(e.ingredients))), m = 0, y = (e) => {
				if (m >= l) return;
				let t = { ...c };
				for (let { used: i } of e) for (let [e, n] of Object.entries(i)) I(t, e, n);
				if (Object.entries(t).some(([e, t]) => i(e) < t)) return;
				let n = k(t);
				if (p.has(n)) return;
				let a = function(e, t) {
					let i = Math.floor(e / t), n = e % t / t;
					return n ? [[i, 1 - n], [i + 1, n]] : [[i, 1]];
				}(e.reduce((e, t) => e + t.score, 0), u);
				if (!a.every(([e]) => s.has(e))) return;
				let o = s.get(a[0][0]), d = a.map(([e, t]) => ({
					tier: e,
					chance: t,
					key: s.get(e).key
				}));
				p.add(n), m++, r.push({
					...o,
					name: `${o.name.replace(/^(普通|优质|卓越|完美|臻品)/, "")}（混星）`,
					id: `${o.id}:mix:${n}`,
					sourceRecipeId: o.id,
					ingredients: t,
					qualityOutputs: d
				});
			};
			if (f.reduce((e, t) => e * t.length, 1) <= l) {
				let e = (t, i) => {
					if (t === f.length) return void y(i);
					for (let n of f[t]) e(t + 1, [...i, n]);
				};
				e(0, []);
			} else {
				a = !0;
				let e = Array.from({ length: 17 }, (e, t) => f.map((e, i) => e.reduce((e, n) => Math.abs(n.score - (1 + t / 4) * o[i].quantity) < Math.abs(e.score - (1 + t / 4) * o[i].quantity) ? n : e)));
				if (f.some((e) => e.some((e) => Object.keys(e.used).some((e) => Number.isFinite(i(e)))))) {
					let e = (e) => Math.min(...Object.entries(e.used).map(([e, t]) => i(e) / t));
					y(f.map((t) => t.reduce((t, i) => e(i) > e(t) ? i : t)));
				}
				for (let t of (e.forEach(y), [
					0,
					4,
					8,
					12,
					16,
					2,
					6,
					10,
					14
				])) {
					for (let [i, n] of f.entries()) for (let l = 0; l <= 8; l++) {
						let r = [...e[t]];
						r[i] = n[Math.round(l / 8 * (n.length - 1))], y(r);
					}
					if (m >= l) break;
				}
			}
		}
		return {
			recipes: r,
			limited: a
		};
	}
	function k(e) {
		return Object.entries(e).sort(([e], [t]) => e.localeCompare(t)).map(([e, t]) => `${e}=${t}`).join("|");
	}
	function x(e, t) {
		return Object.fromEntries((e.qualityOutputs ?? [{
			key: e.key,
			chance: 1
		}]).map(({ key: e, chance: i }) => [e, i * t]));
	}
	let v = {
		bonus: .25,
		chance: .8
	}, P = {
		dry: 1,
		rich: 3
	}, w = (e) => `seed:${e}`, M = (e) => Number.isFinite(Number(e)) ? Math.max(0, Number(e)) : 0, N = (e) => Math.min(1, M(e)), q = (e, t) => M(e) * (1 - N(t));
	function A(e, t) {
		let [i, n] = t ?? [];
		return i > 0 ? M(e) / i * M(n) : 0;
	}
	let O = (e, t, i) => {
		i > 1e-8 && (e[t] = (e[t] ?? 0) + i);
	}, B = new Set([
		"3:300000",
		"3:300001",
		"3:301000",
		"3:301001",
		"3:302001",
		"3:305901",
		"3:305902"
	]), G = new Set([
		"3:303000",
		"3:303001",
		"3:303004",
		"3:303007"
	]), C = {
		0xf57bd: "craft",
		1104901: "craft",
		1105201: "ore",
		1105701: "ore"
	};
	function j(e, t, i) {
		let n = Object.keys(e).filter((t) => e[t] > 0 && ("ore" !== i && B.has(t) || "craft" !== i && G.has(t)));
		return 1 === n.length && t > 0 ? { [n[0]]: N(t) } : {};
	}
	function $(e, t, i) {
		let n = j(e, i);
		for (let i of ["craft", "ore"]) for (let [l, r] of Object.entries(j(e, t?.[i], i))) O(n, l, r);
		return n;
	}
	function D({ openingStock: e = {}, seedInputs: t, availablePlots: i, plots: n = {
		dry: M(i),
		rich: 0
	}, farm: l, collections: r = [], ingredientOffers: a = [], stationActions: s = [], stationCapacities: o = {}, feedCakes: u = [], effectivePrices: c = {}, maxSaleUnits: f = 1 / 0, feedEfficiency: p = 1, foodRestoreBonus: m = 0, ranch: y = null, fertileHarvest: h = v, cookingQualityGroups: g = {}, boundedAllocation: I = !1, window: k = null, refineCookingGroups: A = null }) {
		let { crops: B, offers: G, openingSeeds: C, nextResetAt: j, homeLevel: R } = t, K = k ? function({ startAt: e, endAt: t }, i) {
			let n = [];
			for (let l = e, r = i; l < t; l = r, r += 864e5) {
				let e = Math.min(r, t);
				e > l && n.push({
					startAt: l,
					endAt: e,
					seconds: (e - l) / 1e3
				});
			}
			return n;
		}(k, j) : [], E = k ? (k.endAt - k.startAt) / 864e5 : 1, F = [], L = Object.fromEntries(Object.entries(y?.baseOutputs ?? {}).map(([e, t]) => [e, t * E])), W = { ...L }, z = {}, T = K.map((e) => ({
			dry: n.dry * e.seconds,
			rich: n.rich * e.seconds
		})), U = K.map(() => ({})), H = {};
		if (k) {
			for (let [t, i] of Object.entries(e)) O(z, t, M(i));
			for (let [e, t] of Object.entries(C)) O(z, w(e), M(t));
			for (let e of k.standingCrops ?? []) {
				let t = e.dueAt ?? k.endAt;
				if (K.forEach((i, n) => {
					let l = (Math.min(i.endAt, t) - i.startAt) / 1e3;
					l > 0 && (T[n][e.field] = Math.max(0, T[n][e.field] - l * e.plots));
				}), null === e.dueAt || e.dueAt >= k.endAt) continue;
				let i = K.findIndex((t) => Math.max(k.startAt, e.dueAt) < t.endAt);
				for (let [t, n] of Object.entries(e.rewards)) O(W, t, n), t.startsWith("seed:") && i >= 0 && O(U[i], t, n);
			}
			for (let [e, t] of Object.entries(z)) e.startsWith("seed:") && O(H, e, t);
			for (let e of U) for (let [t, i] of Object.entries(e)) O(H, t, i);
		}
		let _ = new Set([...Object.keys(W), ...Object.keys(z)]), V = (e) => {
			for (let t of (F.push(e), Object.keys(e.outputs || {}))) e.outputs[t] > 1e-8 && _.add(t);
		}, Y = (e, t) => n[t] > 0 && (e.fieldTypes ?? [1, 3]).includes(P[t]), J = B.filter((e) => Object.keys(P).some((t) => Y(e, t))), Q = J.length > 0 ? (M(l.plantPoints) + M(l.harvestPoints) + (J.some((e) => e.needsWater) ? M(l.waterPoints) : 0)) * E : 0, X = new Set(J.map((e) => e.seedId));
		for (let e of G) {
			if (!X.has(e.seed) || !(e.packs > 0)) continue;
			let t = w(e.seed);
			k ? K.forEach((i, n) => {
				let l = 0 === n ? e.remainingToday ?? 0 : e.packs;
				l <= 0 || (O(H, t, l * e.packSize), V({
					kind: "buy",
					offer: e,
					period: n,
					outputs: { [t]: e.packSize },
					upper: l,
					coins: -e.cost
				}));
			}) : V({
				kind: "buy",
				offer: e,
				outputs: { [t]: e.packSize },
				upper: e.packs,
				coins: -e.cost
			});
		}
		for (let e of a) e.quota > 1e-8 && V({
			kind: "buy-ingredient",
			offer: e,
			outputs: { [e.key]: 1 },
			upper: e.quota,
			coins: -e.cost
		});
		if (k) for (let e of B) H[w(e.seedId)] > 0 && e.upgrade > 0 && e.next && O(H, w(e.next), 1);
		for (let e of J) {
			let t = d(e.seconds, l), i = Object.keys(P).filter((t) => Y(e, t)), r = Object.fromEntries(i.map((t) => [t, function(e, t, i = "dry", n = v) {
				let l = N(e.upgrade / 1e4), r = Math.min(1 - l, N(e.returnSame / 1e4)), a = {}, s = "rich" === i ? 1 + n.chance * n.bonus : 1, o = t.harvestBonus ?? 0, d = e.quantity * s * (1 - l) + o, u = e.upper ? e.upper[1] * s * l : 0, c = d + u;
				return O(a, e.cropKey, d), e.upper && O(a, e.upper[0], u), e.surprise && O(a, e.surprise[0], e.surprise[1] * s * N(e.surprise[2] / 1e4)), O(a, w(e.seedId), r * (e.sameSeedQuantity ?? 1) + N(t.harvestRecovery)), e.next && O(a, w(e.next), l * (e.nextSeedQuantity ?? 1)), {
					inputs: { [w(e.seedId)]: 1 - N(t.plantingSave) },
					outputs: a,
					harvested: c
				};
			}(e, l, t, h)])), a = (n, l) => {
				let a = i.reduce((e, t) => e + n[t], 0);
				if (!(a > 0)) return;
				let s = Object.fromEntries(i.map((e) => [e, n[e] / a])), o = {};
				for (let e of i) for (let [t, i] of Object.entries(r[e].outputs)) O(o, t, i * s[e]);
				V({
					kind: "crop",
					crop: e,
					period: l,
					plotSeconds: t,
					fieldShares: s,
					harvests: r,
					outputs: o,
					inputs: r[i[0]].inputs
				});
			};
			if (k) {
				if (!(H[w(e.seedId)] > 0)) continue;
				K.forEach((e, i) => {
					t < e.seconds && a(T[i], i);
				});
			} else a(n, void 0);
		}
		for (let e of r) e.batchesPerDay > 1e-8 && Object.keys(e.expectedPerBatch).length && V({
			kind: "collection",
			col: e,
			outputs: e.expectedPerBatch,
			points: q(e.workPoints / e.batchesPerDay, e.satietyReduction5001),
			upper: e.batchesPerDay
		});
		Object.keys(y?.bonusOutputs ?? {}).length > 0 && V({
			kind: "ranch-bonus",
			outputs: y.bonusOutputs,
			points: y.staffedPoints,
			upper: E
		});
		let Z = s.filter((e) => o[e.stationInstanceId] > 0 && e.effectiveSeconds > 0), ee = Z, et = (e) => {
			let t = e.recipe.ingredients || {};
			if (!Object.keys(t).every((e) => _.has(e))) return !1;
			let i = e.expectedYieldPerBatch ?? e.recipe.quantity ?? 1, n = $(t, e.facilityRefundRates, e.petGuid ? e.materialRefundProb : 0), l = { ...n };
			for (let [t, n] of Object.entries(x(e.recipe, i))) O(l, t, n);
			return V({
				kind: "recipe",
				a: e,
				inputs: t,
				outputs: l,
				refunds: n,
				expected: i,
				points: e.petGuid ? q(e.recipe.configuredWorkerFoodPoints, e.satietyReduction5001) : 0
			}), !0;
		};
		function ei() {
			for (; ee.length;) {
				let e = ee.filter((e) => !et(e));
				if (e.length === ee.length) break;
				ee = e;
			}
		}
		ei();
		let en = !1;
		for (let e of [!0, !1]) {
			let t = new Map();
			for (let i of Z) g[i.recipe.group] && !!i.recipe.prep === e && (t.has(i.stationInstanceId) || t.set(i.stationInstanceId, []), t.get(i.stationInstanceId).push(i));
			for (let e of t.values()) {
				let t = new Map(e.map((e) => [e.recipe.id, e])), i = new Set(e.map((e) => e.recipe.group)).size, n = e.map((e) => e.recipe), l = (e) => _.has(e) ? 1 / 0 : 0, r = i > 12 ? 18 : void 0, a = A ? S(n, g, l, (e) => A.has(e) ? 1 / 0 : r) : S(n, g, l, r);
				for (let e of (en ||= a.limited, a.recipes)) e.sourceRecipeId && et({
					...t.get(e.sourceRecipeId),
					recipe: e
				});
			}
			ei();
		}
		for (let e of u) _.has(e.key) && e.foodRestorePoints > 0 && V({
			kind: "feed",
			cake: e,
			inputs: { [e.key]: 1 },
			points: -e.foodRestorePoints * (1 + M(m)) * N(p)
		});
		for (let e of _) !e.startsWith("seed:") && c[e]?.price > 0 && V({
			kind: "sell",
			key: e,
			inputs: { [e]: 1 },
			coins: c[e].price
		});
		let el = [], er = [], ea = (e, t) => {
			let i = F.map(e);
			(i.some(Boolean) || !(t >= 0)) && (el.push(i), er.push(t));
		}, es = new Set([...Object.keys(W), ...F.flatMap((e) => [...Object.keys(e.inputs || {}), ...Object.keys(e.outputs || {})])]), eo = (e, t) => (e.inputs?.[t] || 0) - (e.outputs?.[t] || 0);
		for (let e of es) if (ea((t) => eo(t, e), (W[e] || 0) + (z[e] || 0)), k && e.startsWith("seed:")) {
			let t = z[e] || 0;
			for (let i = 0; i < K.length - 1; i++) ea((t) => t.period <= i ? eo(t, e) : 0, t += U[i][e] || 0);
		}
		for (let { key: e, quota: t } of a) t > 1e-8 && ea((t) => "buy-ingredient" === t.kind ? t.outputs[e] || 0 : "recipe" === t.kind ? -Math.max(0, eo(t, e)) : 0, 0);
		for (let e of (ea((e) => e.points || 0, -Q), Object.keys(P))) k ? K.forEach((t, i) => {
			ea((t) => t.period === i ? (t.fieldShares?.[e] ?? 0) * (t.plotSeconds ?? 0) / 86400 : 0, T[i][e] / 86400);
		}) : ea((t) => (t.fieldShares?.[e] ?? 0) * (t.plotSeconds ?? 0) / 86400, n[e]);
		for (let [e, t] of Object.entries(o)) ea((t) => t.a?.stationInstanceId === e ? t.a.effectiveSeconds / 86400 : 0, t / 86400);
		F.forEach((e, t) => {
			Number.isFinite(e.upper) && ea((e, i) => Number(t === i), e.upper);
		}), Number.isFinite(f) && ea((e) => Number("sell" === e.kind), f);
		let ed = F.map((e) => e.coins || 0), eu = A ? {
			maxPivots: 25e3,
			keepFeasible: !0
		} : I ? {
			maxPivots: 3200,
			keepFeasible: !0
		} : void 0, ec = (0, b.y)(el, er, ed, eu);
		if ("numerical-error" === ec.status) {
			let e = (0, b.y)(el, er, ed, {
				...eu,
				keepFeasible: !0,
				stabilize: !0
			});
			("optimal" === e.status || "feasible" === e.status) && (ec = {
				...e,
				status: "feasible"
			});
		}
		if ("optimal" !== ec.status && "feasible" !== ec.status) return {
			feasible: !1,
			feedingInfeasible: "infeasible" === ec.status && !en,
			infeasibilityStatus: "infeasible" !== ec.status || en ? "search-exhausted" : "feeding-infeasible",
			exact: "infeasible" === ec.status && !en,
			netCoins: -1 / 0,
			grossCoins: 0,
			seedCost: 0,
			batchesByAction: [],
			totalSoldUnits: 0
		};
		let ef = {}, ep = { ...W }, em = {}, ey = {}, eh = {}, eb = { ...L }, eg = 0, eI = {}, eS = {}, ek = {}, ex = [], ev = {}, eP = [], ew = [], eM = [], eN = [], eq = [], eA = new Map(), eO = {
			dry: 0,
			rich: 0
		}, eB = 0, eG = 0, eC = 0, ej = 0, e$ = 0, eD = Q, eR = 0;
		F.forEach((e, t) => {
			let i = ec.x[t], n = "buy" === e.kind || "buy-ingredient" === e.kind, l = k && n ? Math.min(e.upper, Math.ceil(i - 1e-8)) : i;
			if (!(l > 1e-8)) return;
			let r = "sell" === e.kind ? ey : ef, a = n ? em : ep;
			for (let [t, i] of Object.entries(e.inputs || {})) O(r, t, i * l);
			for (let [t, i] of Object.entries(e.outputs || {})) O(a, t, i * l);
			if (eD += Math.max(0, e.points || 0) * l, eR += Math.max(0, -(e.points || 0)) * l, "buy" === e.kind) {
				eG += e.offer.cost * l;
				let t = eA.get(e.offer.seed) ?? {
					...e.offer,
					averagePacks: 0,
					quantity: 0
				};
				eA.has(e.offer.seed) || (eA.set(e.offer.seed, t), eN.push(t)), t.averagePacks += l, t.quantity += l * e.offer.packSize, k && (t.windowPurchases ??= []).push({
					at: K[e.period].startAt,
					packs: l,
					available: e.upper
				});
			} else if ("buy-ingredient" === e.kind) {
				eC += e.offer.cost * l;
				let t = l, i = [...e.offer.orders].sort((e, t) => Number(e.assumed) - Number(t.assumed)).flatMap((e) => {
					let i = Math.min(t, e.available);
					return t -= i, i > 1e-8 ? [{
						...e,
						quantity: i
					}] : [];
				}).sort((e, t) => e.at - t.at);
				eq.push({
					...e.offer,
					quantity: l,
					orders: i
				});
			} else if ("crop" === e.kind) {
				let t = e.crop;
				for (let [i, n] of (e$ += e.plotSeconds * l, Object.entries(e.fieldShares))) {
					let r = l * n;
					if (!(r > 1e-8)) continue;
					eO[i] += e.plotSeconds * r;
					let a = "dry" === i ? t.seedId : `${t.seedId}:rich`, s = ev[a] ??= {
						seedId: t.seedId,
						field: i,
						cropKey: t.cropKey,
						cropName: t.name,
						cycles: 0,
						quantity: 0,
						plotSeconds: 0,
						seedCost: 0
					};
					s.cycles += r, s.quantity += r * e.harvests[i].harvested, s.plotSeconds += e.plotSeconds * r;
				}
			} else if ("collection" === e.kind) {
				for (let [t, i] of Object.entries(e.outputs)) O(ek, t, i * l);
				eM.push({
					slotInstanceId: e.col.slotInstanceId,
					name: e.col.name,
					batches: l,
					hours: e.col.activeSeconds * l / e.col.batchesPerDay / 3600,
					satietyPoints: l * e.points
				});
			} else if ("ranch-bonus" === e.kind) for (let [t, i] of (eg = l / E, Object.entries(e.outputs))) O(eb, t, i * l);
			else if ("recipe" === e.kind) {
				let t = e.a;
				for (let [t, i] of Object.entries(e.refunds)) O(eS, t, i * l);
				for (let [e, i] of Object.entries(x(t.recipe, l * (t.extraOutputExpectedPerBatch || 0)))) O(eI, e, i);
				ex.push({
					recipeId: t.recipe.id,
					recipeName: t.recipe.name,
					outputKey: t.recipe.key,
					sourceRecipeId: t.recipe.sourceRecipeId,
					qualityOutputs: t.recipe.qualityOutputs,
					kind: t.recipe.kind || "craft",
					stationInstanceId: t.stationInstanceId,
					buildingName: t.buildingName,
					petGuid: t.petGuid,
					petName: t.petName,
					batches: l,
					produced: l * e.expected,
					effectiveSeconds: t.effectiveSeconds,
					totalSeconds: l * t.effectiveSeconds,
					ingredients: t.recipe.ingredients,
					activeEffects: t.activeEffects,
					extraOutputExpected: l * (t.extraOutputExpectedPerBatch || 0),
					materialRefundProb: t.materialRefundProb,
					facilityRefundRates: t.facilityRefundRates,
					refundsPerBatch: e.refunds,
					satietyPoints: l * e.points
				});
			} else if ("feed" === e.kind) ew.push({
				key: e.cake.key,
				name: e.cake.name,
				grade: e.cake.grade,
				pieces: l,
				points: -l * e.points
			});
			else if ("sell" === e.kind) {
				let { price: t, source: i } = c[e.key];
				ej += l, eB += l * t, eP.push({
					key: e.key,
					quantity: l,
					unitPrice: t,
					priceSource: i,
					revenue: l * t
				});
			}
		});
		let eK = [];
		for (let t of es) {
			let i = t.startsWith("seed:"), n = ep[t] || 0, l = em[t] || 0, r = ef[t] || 0, a = ey[t] || 0;
			if (1e-8 >= Math.max(n, l, r, a)) continue;
			let s = M(k ? z[t] : i ? C[Number(t.slice(5))] : e[t]), o = (k ? s : 0) + n + l - r - a;
			if (o < -1e-5) return {
				feasible: !1,
				feedingInfeasible: !1,
				infeasibilityStatus: "search-exhausted",
				exact: !1,
				netCoins: -1 / 0,
				grossCoins: 0,
				seedCost: 0,
				batchesByAction: [],
				totalSoldUnits: 0
			};
			O(eh, t, o);
			let d = i ? Number(t.slice(5)) : null;
			eK.push({
				key: t,
				seedId: d,
				name: i ? B.find((e) => e.seedId === d)?.name : y?.names?.[t],
				produced: n,
				purchased: l,
				used: r,
				sold: a,
				balance: 1e-5 > Math.abs(o) ? 0 : o,
				opening: s
			});
		}
		for (let e of eN) {
			let t = Math.max(0, e.quantity - M(C[e.seed]));
			e.packsForDailyShare = t > 1e-8 ? Math.ceil(t / e.packSize - 1e-8) : 0;
		}
		let eE = ew.reduce((e, t) => e + t.pieces, 0), eF = new Set(eN.map((e) => e.seed)), eL = (t?.offers || []).filter((e) => !eF.has(e.seed)).map(({ seed: e, name: t }) => ({
			seed: e,
			name: t
		}));
		return {
			feasible: !0,
			feedingInfeasible: !1,
			infeasibilityStatus: null,
			exact: !k && !en && "optimal" === ec.status,
			netCoins: eB - eG - eC,
			grossCoins: eB,
			seedCost: eG,
			ingredientCost: eC,
			totalSoldUnits: ej,
			sold: ey,
			salesRows: eP.sort((e, t) => t.revenue - e.revenue),
			batchesByAction: ex,
			cropCycles: ev,
			remainingStock: eh,
			expectedExtraOutputs: eI,
			expectedMaterialRefunds: eS,
			craftedBoboCount: ex.filter((e) => "bobo-feed" === e.kind).reduce((e, t) => e + t.produced, 0),
			openingBoboUsed: k ? ew.reduce((e, t) => e + Math.min(t.pieces, M(z[t.key])), 0) : 0,
			scheduled: [],
			plotSecondsUsed: e$,
			dailyPlan: {
				rows: eK,
				purchases: eN,
				ingredientPurchases: eq,
				skippedPurchases: eL,
				collection: eM,
				feed: ew.sort((e, t) => e.grade - t.grade),
				feedPieces: eE,
				feedPointsUsed: eD,
				feedPointsRestored: eR,
				feedEfficiency: p,
				foodRestoreBonus: m,
				farmPoints: Q,
				ranch: y ? {
					roster: y.roster,
					slots: y.slots,
					observedCount: y.observedCount,
					unknown: y.unknown,
					excluded: y.excluded,
					mode: y.mode,
					caretaker: y.caretaker,
					caretakerMode: y.caretakerMode,
					caretakerHours: y.caretakerHours,
					satietyReduction: y.satietyReduction,
					caretakerAssignment: y.caretakerAssignment,
					staffedShare: eg,
					satietyPoints: eg * E * y.staffedPoints,
					outputs: eb,
					names: y.names
				} : null,
				nextResetAt: j,
				homeLevel: R,
				collectedExpected: ek,
				cookingMixLimited: en,
				window: k ? {
					startAt: k.startAt,
					endAt: k.endAt,
					periods: K,
					purchaseQuotaUnknown: G.filter((e) => null === e.remainingToday).length
				} : void 0,
				plots: {
					available: n,
					usedSeconds: eO,
					richYieldFactor: 1 + h.chance * h.bonus,
					fertileHarvest: h,
					soilHarvestBonus: l.harvestBonus ?? 0
				}
			}
		};
	}
	let R = new Map([
		["500134", 0],
		["500207", 1],
		["500208", 1],
		["500209", 1]
	]);
	function K(e, t, i, n, l) {
		let { recommendation: r, ...a } = e, s = void 0 === l ? r.current : l, o = new Set(r.observedGuids), d = new Set(), u = new Map();
		for (let e of t) {
			if (!e.guid || d.has(e.guid) || e.guid === s?.guid || i.has(e.guid) || "capture-candidate" === e.source) continue;
			d.add(e.guid);
			let t = u.get(e.speciesId) ?? [];
			t.push(e), u.set(e.speciesId, t);
		}
		let c = r.species.flatMap((e) => {
			if (!u.has(e.id) || !e.outputs.some((e) => e.perDay > 0)) return [];
			let t = e.outputs.reduce((e, t) => e + t.perDay * (n[t.key]?.price ?? 0), 0);
			return [{
				pet: e,
				value: t
			}];
		}).sort((e, t) => {
			let i = t.value - e.value;
			return Math.abs(i) > 1e-7 ? i : (R.get(e.pet.id) ?? 2) - (R.get(t.pet.id) ?? 2) || e.pet.id.localeCompare(t.pet.id, "en", { numeric: !0 });
		}), f = new Map(), p = {}, m = a.slots ?? 0;
		for (let { pet: e } of c) {
			if (m <= 0) break;
			let t = u.get(e.id), i = [...t.filter((e) => o.has(e.guid)), ...t.filter((e) => !o.has(e.guid))].slice(0, m);
			f.set(e, i.length), p[e.id] = i.map((e) => ({
				guid: e.guid,
				name: e.displayName,
				alreadyGrazing: o.has(e.guid)
			})), m -= i.length;
		}
		let y = f.size > 0 && !!s;
		return {
			ranch: {
				...a,
				...function(e, t, i, n) {
					let l = {};
					for (let [t, i] of e) for (let e of t.outputs) l[e.key] = (l[e.key] ?? 0) + e.perDay * i;
					let r = (e) => Object.fromEntries(Object.entries(l).flatMap(([t, i]) => i * e > 0 ? [[t, i * e]] : []));
					return {
						roster: [...e].map(([e, t]) => ({
							id: e.id,
							name: e.name,
							count: t
						})),
						baseOutputs: r(i),
						bonusOutputs: r(n),
						names: Object.fromEntries(Object.keys(l).flatMap((e) => {
							let i = t[e]?.name ?? t[e];
							return "string" == typeof i ? [[e, i]] : [];
						}))
					};
				}(f, r.names, r.baseFactor, y ? s.bonusFactor : 0),
				mode: "recommended",
				unknown: 0,
				excluded: 0,
				caretaker: y ? s.name : null,
				caretakerMode: y ? "budgeted" : "unassigned",
				caretakerHours: y ? r.hours : 0,
				staffedPoints: y ? s.staffedPoints : 0,
				satietyReduction: y ? s.satietyReduction : 0,
				caretakerAssignment: {
					currentGuid: r.caretakerGuid,
					currentName: a.caretaker,
					currentKnown: !!r.buildingGuid,
					recommended: y ? s : null
				}
			},
			members: p
		};
	}
	let E = (e) => Math.max(0, Math.floor(e + 1e-7)), F = new Set([
		"2009001",
		"1010701",
		"1002401",
		"3306001"
	]), L = (e) => "technology" === e.sourceKind && F.has(e.id);
	function W(e, t, i, n, l) {
		let r = `${e.guid}:${t}`;
		if (i && Object.hasOwn(i, r)) {
			let e = i[r];
			if (!e) return {
				talents: [],
				source: "manual-none"
			};
			let t = n.get(String(e)) || null;
			return {
				talents: t ? [t] : [],
				source: "manual"
			};
		}
		let a = e.talentsByLabor?.[t] || [];
		if (a.length > 0) {
			let e = new Set(), t = [];
			for (let i of a) {
				let l = String(i);
				if (e.has(l)) continue;
				e.add(l);
				let r = n.get(l);
				r && t.push(r);
			}
			return t.sort((e, t) => t.level - e.level || e.id.localeCompare(t.id)), {
				talents: t,
				source: "observed"
			};
		}
		return l ? {
			talents: [],
			source: e.talentObserved ? "observed-none" : "assumed-none"
		} : {
			talents: [],
			source: "none"
		};
	}
	function z(e, { observedTechLevels: t, playerLevel: i, enabledRecipeIds: n, observedUnlockedRecipeIds: l, manualConfirmedRecipeIds: r, recipeId: a } = {}) {
		let s = String(a ?? "");
		if (n instanceof Set) {
			let t = n.has(s);
			return {
				unlocked: t,
				status: t ? "explicit-enabled" : "excluded-by-filter",
				kind: "explicit",
				unlock: e ? String(e) : null
			};
		}
		if (s && l?.has(s)) return {
			unlocked: !0,
			status: "save-confirmed",
			kind: "observed",
			unlock: e ? String(e) : null
		};
		let o = r instanceof Set ? r : Array.isArray(r) ? new Set(r.map(String)) : null;
		if (o && s && o.has(s)) return {
			unlocked: !0,
			status: "manual-confirmed",
			kind: "manual",
			unlock: e ? String(e) : null
		};
		if (!e) return {
			unlocked: !0,
			status: "free",
			kind: "free",
			unlock: null
		};
		let d = String(e), u = /^11012#(\d+)#(\d+)$/.exec(d);
		if (u) {
			let e = u[1], i = Number(u[2]), n = (t?.[e] ?? 0) >= i;
			return {
				unlocked: n,
				status: n ? "proven-tech" : "unmet-tech",
				kind: "tech",
				unlock: d
			};
		}
		let c = /^2004#(\d+)$/.exec(d);
		if (c) {
			let e = Number(c[1]);
			if (!Number.isInteger(i)) return {
				unlocked: !1,
				status: "unverified-level",
				kind: "level",
				unlock: d
			};
			let t = i >= e;
			return {
				unlocked: t,
				status: t ? "proven-level" : "unmet-level",
				kind: "level",
				unlock: d
			};
		}
		let f = d.split("#")[0];
		return {
			unlocked: !1,
			status: "unverified-condition",
			kind: "12045" === f ? "quest" : "61001" === f ? "reputation" : "unknown",
			unlock: d
		};
	}
	function T(e, t, i) {
		let n = i?.buffs?.["5001"], l = n?.type === 2 ? 1e4 : 1, r = [], s = 0, o = new Set();
		for (let i of e) {
			if (!i || o.has(i.id)) continue;
			o.add(i.id);
			let e = a(i, t).filter((e) => "5001" === e.buffId && e.params?.length);
			if (e.length) for (let t of e) {
				let e = t.params[0] / l;
				s += t.params[0], r.push({
					id: i.id,
					name: i.name,
					sourceKind: i.sourceKind || (i.laborId ? "talent" : "technology"),
					value: e
				});
			}
		}
		return {
			reduction: Math.min(1, Math.max(0, s / l)),
			sources: r
		};
	}
	function U({ recipe: e, buildingId: t, pet: i, score: n, talents: l = [], activeTechs: r = [], productionData: s, profile: o }) {
		if (!e || !o || Array.isArray(e.allowedBuildIds) && e.allowedBuildIds.length > 0 && !e.allowedBuildIds.includes(String(t))) return null;
		let d = !!i;
		if (!d && e.isNeedPet) return null;
		let u = { ...o.conditions };
		null == u["2021"] && e.stationType && (u["2021"] = String(e.stationType));
		let f = new Map();
		if (d) for (let e of l) e && !f.has(`talent:${e.id}`) && f.set(`talent:${e.id}`, e);
		for (let e of r) e && !f.has(`tech:${e.id}`) && f.set(`tech:${e.id}`, e);
		let p = [...f.values()], m = Number(e.timeSeconds) > 0 ? Number(e.timeSeconds) : 10, y = c(s, d ? n : 0, o, u, p, m);
		if (!y || y.unsupported || !Number.isFinite(y.effectiveSeconds) || y.effectiveSeconds <= 0) return null;
		let h = 0, b = 0, g = function(e, t) {
			let i = {}, n = [], l = new Set();
			for (let r of e) {
				let e = C[r.id];
				if (!(!e || "technology" !== r.sourceKind || l.has(r.id))) for (let s of (l.add(r.id), a(r, t))) {
					if ("2023" !== s.buffId || !(s.params?.[0] > 0)) continue;
					let t = s.params[0] / 1e4;
					i[e] = N((i[e] ?? 0) + t), n.push({
						id: r.id,
						name: r.name,
						sourceKind: "technology",
						buffId: "2023",
						value: t
					});
				}
			}
			return {
				rates: i,
				effects: n
			};
		}(r, u), I = [...g.effects];
		for (let e of p) {
			let t = a(e, u), i = L(e);
			for (let n of t) if ("2011" === n.buffId && n.params?.length) I.push({
				id: e.id,
				name: e.name,
				sourceKind: e.sourceKind || (e.laborId ? "talent" : "technology"),
				buffId: "2011",
				value: n.params[0] / 1e4
			});
			else if ("2022" === n.buffId && (d || i) && n.params?.length >= 2) {
				let t = n.params[0] / 1e4 * n.params[1];
				h += t, I.push({
					id: e.id,
					name: e.name,
					sourceKind: e.sourceKind || "technology",
					buffId: "2022",
					value: t
				});
			} else if ("2013" === n.buffId && d && n.params?.length) {
				let t = n.params[0] / 1e4;
				b = Math.min(1, b + t), I.push({
					id: e.id,
					name: e.name,
					sourceKind: e.sourceKind || "talent",
					buffId: "2013",
					value: t
				});
			}
		}
		let S = d ? T(p, u, s) : {
			reduction: 0,
			sources: []
		};
		for (let e of S.sources) I.push({
			...e,
			buffId: "5001"
		});
		return {
			recipeId: e.id,
			buildingId: String(t),
			working: d,
			baseSeconds: m,
			effectiveSeconds: y.effectiveSeconds,
			guaranteedYieldPerBatch: e.quantity ?? 1,
			expectedYieldPerBatch: (e.quantity ?? 1) + h,
			extraOutputExpectedPerBatch: h,
			materialRefundProb: b,
			facilityRefundRates: g.rates,
			satietyReduction5001: S.reduction,
			activeEffects: I
		};
	}
	function H({ slot: e, pet: t, score: i, talents: n = [], activeTechs: l = [], unlockedTechIds: s = [], unlockedWorldBuffIds: o = [], playerLevel: d, homeCollectionData: u, productionData: f, horizonSeconds: m, dailyAverage: y = !1 }) {
		let h = e.facilityId || (e.profileId?.startsWith("collection-") ? e.profileId.slice(11) : null), b = null != e.activeSeconds ? Math.max(0, Math.min(m, Number(e.activeSeconds))) : m * (Math.max(0, Math.min(24, Number(e.hoursPerDay ?? 24))) / 24);
		if (!t || !h || b <= 0) return {
			working: !1,
			activeSeconds: b,
			completeBatches: 0,
			guaranteedOutputs: {},
			expectedOutputs: {},
			arrivalsByKey: {},
			satietyReduction5001: 0,
			satiety5001Sources: [],
			activeEffects: []
		};
		let g = n.find((e) => e.effects?.some((e) => "2001" === e.buffId || "2004" === e.buffId)) || n[0] || null, I = Array.isArray(e.worldIds) && e.worldIds.length ? [...new Set([...o, ...e.worldIds])] : o, S = p(u, h, {
			workerId: t.speciesId,
			score: i,
			talentId: g?.id || "",
			technologyIds: s,
			worldIds: I,
			hoursPerDay: 24,
			working: !0,
			enabled: !0
		}, d);
		if (!S || !S.rows?.length) return {
			working: !1,
			activeSeconds: b,
			completeBatches: 0,
			guaranteedOutputs: {},
			expectedOutputs: {},
			arrivalsByKey: {},
			satietyReduction5001: 0,
			satiety5001Sources: [],
			activeEffects: []
		};
		let k = {}, x = {}, v = {}, P = 0;
		for (let e of S.rows) for (let t of e.sources || []) {
			let i = t.output?.intervalSeconds;
			if (!(i > 0) || !Number.isFinite(i)) continue;
			let n = y ? b / i : Math.floor((b + 1e-7) / i);
			if (e.key === S.rows[0]?.key && (P = Math.max(P, n)), n <= 0) continue;
			let l = Number(t.probability ?? 1), r = Number(t.quantity ?? 0), a = t.output?.expectedPerBatch ?? r * l;
			if (x[e.key] = (x[e.key] || 0) + n * a, l >= .9999999 && r > 0 && (k[e.key] = (k[e.key] || 0) + n * r, !y)) {
				v[e.key] || (v[e.key] = []);
				for (let t = 1; t <= n; t++) v[e.key].push({
					readyAt: t * i,
					qty: r
				});
			}
		}
		for (let e of Object.keys(v)) v[e].sort((e, t) => e.readyAt - t.readyAt);
		let w = {
			...S.facility.profile.conditions,
			2036: `${h}01`,
			2024: S.rows[0]?.sources?.[0]?.element || "1"
		}, M = [...n, ...l], N = c(f, i, S.facility.profile, w, M), q = T(M, w, f), A = [];
		for (let e of M) for (let t of a(e, w)) [
			"2001",
			"2004",
			"5001"
		].includes(t.buffId) && t.params?.length && A.push({
			id: e.id,
			name: e.name,
			sourceKind: e.sourceKind || (e.laborId ? "talent" : "technology"),
			buffId: t.buffId,
			value: t.params[0] / 1e4
		});
		return {
			working: !0,
			activeSeconds: b,
			completeBatches: P,
			guaranteedOutputs: k,
			expectedOutputs: x,
			arrivalsByKey: v,
			satietyReduction5001: q.reduction,
			satiety5001Sources: q.sources,
			activeEffects: A,
			otherEffects: N ? r(S.facility.profile, N.effects || []) : []
		};
	}
	function _(e, t, i, n) {
		let l = {}, r = t.map(() => 0);
		for (let t of e) {
			let e = n ? [...t].sort(n) : t, a = 0;
			for (let t of e) (a += t.dur) <= i + 1e-7 && (l[t.cropKey] || (l[t.cropKey] = []), l[t.cropKey].push({
				readyAt: a,
				qty: t.yieldPerCycle
			}), r[t.idx]++);
		}
		for (let e of Object.values(l)) e.sort((e, t) => e.readyAt - t.readyAt);
		return {
			arrivals: l,
			completedByCropIdx: r
		};
	}
	function V(e) {
		return e.length ? e.map((e) => `${e.cropKey}:${e.dur}:${e.yieldPerCycle}`).sort().join(",") : "";
	}
	function Y({ batchActions: e, batchCounts: t, arrivalsByKey: i, openingStock: n, cropHarvestArrivals: l, horizonSeconds: r, boboRecipeId: a }) {
		let s = () => {
			let e = new Map(), t = (t, i, n) => {
				n > 0 && (e.has(t) || e.set(t, []), e.get(t).push({
					readyAt: i,
					qty: n
				}));
			};
			for (let [e, i] of Object.entries(n || {})) {
				let n = E(i);
				n > 0 && t(e, 0, n);
			}
			for (let [e, n] of Object.entries(i || {})) for (let i of n) t(e, i.readyAt, i.qty);
			for (let [e, i] of Object.entries(l || {})) for (let n of i) t(e, n.readyAt, n.qty);
			for (let t of e.values()) t.sort((e, t) => e.readyAt - t.readyAt);
			return e;
		}, o = (e, t) => {
			let i = 0;
			for (let [n, l] of t) {
				let t = e.get(n);
				if (!t || !t.length) return null;
				let r = l;
				for (let e of t) {
					if (r <= 1e-7) break;
					i = Math.max(i, e.readyAt), r -= Math.min(r, e.qty);
				}
				if (r > 1e-7) return null;
			}
			return i;
		}, d = (e, t, i) => {
			let n = e.get(t), l = i, r = 0;
			for (; l > 1e-7 && r < n.length;) {
				let e = Math.min(l, n[r].qty);
				n[r].qty -= e, l -= e, n[r].qty <= 1e-7 && r++;
			}
			r > 0 && n.splice(0, r);
		}, u = (e, t, i, n) => {
			if (!(n > 0)) return;
			e.has(t) || e.set(t, []);
			let l = e.get(t);
			l.push({
				readyAt: i,
				qty: n
			}), l.sort((e, t) => e.readyAt - t.readyAt);
		}, c = e.map((e, i) => ({
			action: e,
			idx: i,
			count: t[i] || 0,
			tier: e.recipe.id === a ? 1 : "craft-prep" === e.recipe.kind || "food-prep" === e.recipe.kind || e.recipe.isIntermediate ? 0 : 2,
			ingEntries: Object.entries(e.recipe.ingredients || {})
		})).filter((e) => e.count > 0);
		if (0 === c.length) return {
			allFeasible: !0,
			exactProven: !0,
			completedByActionIdx: Array(e.length).fill(0),
			lateByActionIdx: Array(e.length).fill(0),
			scheduled: [],
			stationBusyUntil: new Map()
		};
		let f = (i) => {
			let n = s(), l = e.map((e, i) => t[i] || 0), a = new Map(), f = [], p = Array(e.length).fill(0);
			for (;;) {
				let e = [];
				for (let t of c) {
					if (l[t.idx] <= 0) continue;
					let i = o(n, t.ingEntries);
					if (null === i) continue;
					let s = t.action.stationInstanceId, d = Math.max(a.get(s) || 0, i), u = d + t.action.effectiveSeconds;
					u <= r + 1e-7 && e.push({
						item: t,
						start: d,
						end: u,
						inputsReadyAt: i
					});
				}
				if (0 === e.length) break;
				e.sort((e, t) => "ready-first-spt" === i ? e.start - t.start || e.item.tier - t.item.tier || e.item.action.effectiveSeconds - t.item.action.effectiveSeconds || e.item.idx - t.item.idx : "ready-first-lpt" === i ? e.start - t.start || e.item.tier - t.item.tier || t.item.action.effectiveSeconds - e.item.action.effectiveSeconds || e.item.idx - t.item.idx : "earliest-finish" === i ? e.end - t.end || e.item.tier - t.item.tier || e.start - t.start || e.item.idx - t.item.idx : e.item.tier - t.item.tier || e.start - t.start || e.item.action.effectiveSeconds - t.item.action.effectiveSeconds || e.item.idx - t.item.idx);
				let { item: t, start: s, end: m } = e[0];
				for (let [e, i] of t.ingEntries) d(n, e, i);
				a.set(t.action.stationInstanceId, m);
				let y = t.action.recipe.quantity ?? 1;
				u(n, t.action.recipe.key, m, y), l[t.idx]--, p[t.idx]++, f.push({
					actionIdx: t.idx,
					recipeId: t.action.recipe.id,
					recipeName: t.action.recipe.name,
					outputKey: t.action.recipe.key,
					stationInstanceId: t.action.stationInstanceId,
					buildingName: t.action.buildingName,
					petGuid: t.action.petGuid,
					petName: t.action.petName,
					start: s,
					end: m,
					effectiveSeconds: t.action.effectiveSeconds,
					quantity: y,
					activeEffects: t.action.activeEffects
				});
			}
			let m = l.slice(), y = m.reduce((e, t) => e + t, 0);
			return {
				allFeasible: 0 === y,
				totalLate: y,
				exactProven: 0 === y,
				completedByActionIdx: p,
				lateByActionIdx: m,
				scheduled: f,
				stationBusyUntil: a
			};
		}, p = null;
		for (let e of [
			"ready-first-spt",
			"earliest-finish",
			"ready-first-lpt",
			"tier-first"
		]) {
			let t = f(e);
			if (t.allFeasible) return t;
			(!p || t.totalLate < p.totalLate) && (p = t);
		}
		let m = c.reduce((e, t) => e + t.count, 0);
		if (m <= 10) {
			let i = 0, n = (e) => {
				let t = new Map();
				for (let [i, n] of e.entries()) t.set(i, n.map((e) => ({ ...e })));
				return t;
			}, l = (e, t, a, s) => {
				if (s.length === m) return s;
				if (++i > 512) return null;
				let f = [];
				for (let i of c) {
					if (t[i.idx] <= 0) continue;
					let n = o(e, i.ingEntries);
					if (null === n) continue;
					let l = Math.max(a.get(i.action.stationInstanceId) || 0, n), s = l + i.action.effectiveSeconds;
					s <= r + 1e-7 && f.push({
						item: i,
						start: l,
						end: s
					});
				}
				for (let { item: i, start: r, end: o } of (f.sort((e, t) => e.start - t.start || e.end - t.end), f)) {
					let c = n(e);
					for (let [e, t] of i.ingEntries) d(c, e, t);
					let f = i.action.recipe.quantity ?? 1;
					u(c, i.action.recipe.key, o, f);
					let p = [...t];
					p[i.idx]--;
					let m = new Map(a);
					m.set(i.action.stationInstanceId, o);
					let y = l(c, p, m, [...s, {
						actionIdx: i.idx,
						recipeId: i.action.recipe.id,
						recipeName: i.action.recipe.name,
						outputKey: i.action.recipe.key,
						stationInstanceId: i.action.stationInstanceId,
						buildingName: i.action.buildingName,
						petGuid: i.action.petGuid,
						petName: i.action.petName,
						start: r,
						end: o,
						effectiveSeconds: i.action.effectiveSeconds,
						quantity: f,
						activeEffects: i.action.activeEffects
					}]);
					if (y) return y;
				}
				return null;
			}, a = l(s(), e.map((e, i) => t[i] || 0), new Map(), []);
			if (a) {
				let t = Array(e.length).fill(0), i = new Map();
				for (let e of a) t[e.actionIdx]++, i.set(e.stationInstanceId, Math.max(i.get(e.stationInstanceId) || 0, e.end));
				return {
					allFeasible: !0,
					totalLate: 0,
					exactProven: !0,
					completedByActionIdx: t,
					lateByActionIdx: Array(e.length).fill(0),
					scheduled: a,
					stationBusyUntil: i
				};
			}
			return {
				...p,
				exactProven: i <= 512
			};
		}
		return {
			...p,
			exactProven: !1
		};
	}
	function J({ slots: e, individuals: t, assignmentIndex: i, productionData: n, homeCollectionData: l, jointCatalog: r, basePrices: u = {}, unlockedTechIds: c = [], observedTechLevels: f = {}, unlockedWorldBuffIds: p = [], playerLevel: m = null, manualScoreOverrides: y = {}, manualTalentOverrides: I = {}, lockedSlotIds: S = [], forbiddenPets: k = new Set(), outsideOccupancyByPetGuid: v = new Map(), includeOutsideOccupied: P = !1, jointConfig: w = {}, seedAssignments: M = [], exactMaxAssignments: q = 1e3, augmentOnlyPetIdx: O = null, extraIdleFeedPets: B = [], sharedAllocMemo: G = null, reportProgress: C = null }) {
		let j = "u" > typeof performance ? performance.now() : Date.now(), R = e.length, F = t.length, Q = new Set((n?.scores || []).map((e) => Number(e.id))), X = new Map((n?.talents || []).map((e) => [String(e.id), e])), Z = new Map((n?.profiles || []).map((e) => [e.id, e])), ee = new Map(t.map((e, t) => [e.guid, t])), et = (n?.technology || []).filter((e) => c.includes(e.id) && s(e, m)), ei = function(e) {
			let t = new Map(e.map((e) => [e.id, e])), i = 0;
			for (let e of t.values()) for (let t of a(e, {})) "1047" === t.buffId && (i += Number(t.params?.[0]) || 0);
			return Math.max(0, i / 1e4);
		}(et), en = w.daily ?? null, el = en?.window ?? null, { recommendation: er, ...ea } = en?.ranch ?? {}, es = en?.ranch ? ea : null, eo = er ? null : es, ed = new Set(er ? [] : es?.reservedGuids ?? []), eu = new Set(en ? (n?.technology || []).filter(L).flatMap((e) => e.effects.filter((e) => "2022" === e.buffId).flatMap((e) => e.conditions.filter(([e]) => "2021" === e).map(([, e]) => e))) : []), ec = el ? (el.endAt - el.startAt) / 1e3 : en ? 86400 : Math.max(60, Number(w.horizonSeconds ?? 7200)), ef = null === w.maxSaleUnits || void 0 === w.maxSaleUnits || "" === w.maxSaleUnits ? 1 / 0 : Math.max(0, Math.floor(Number(w.maxSaleUnits))), ep = Math.max(1, Math.min(5, Math.floor(Number(w.boboGrade ?? 1)))), em = (r?.boboCakes || []).find((e) => e.grade === ep) || r?.boboCakes?.[0], ey = em?.id || "9102001", eh = em?.key || "3:9002901", eb = {}, eg = new Set([
			...Object.keys(u || {}),
			...Object.keys(w.marketPrices || {}),
			...Object.keys(w.manualPrices || {}),
			...(r?.craftRecipes || []).map((e) => e.key),
			...(r?.foodRecipes || []).map((e) => e.key),
			...(r?.boboCakes || []).map((e) => e.key)
		]), eI = {
			marketPrices: w.marketPrices || {},
			manualPrices: w.manualPrices || {},
			basePrices: u || {},
			saleBonus35: !!w.saleBonus35
		};
		for (let e of eg) eb[e] = (0, h.x7)(e, eI);
		let eS = Array.isArray(w.enabledRecipeIds) ? new Set(w.enabledRecipeIds.map(String)) : null, ek = new Set([...w.manualConfirmedRecipeIds ?? []].map(String));
		if (r && ek.size) for (let { recipeIds: e } of function({ boboCakes: e = [], craftRecipes: t = [], foodRecipes: i = [] }) {
			let n = new Map();
			for (let { recipes: l, kind: r } of [
				{
					recipes: e,
					kind: "feed"
				},
				{
					recipes: t,
					kind: "craft"
				},
				{
					recipes: i,
					kind: "food"
				}
			]) for (let e of l) {
				if (!e.unlock) continue;
				let t = String(e.id), i = e.unlock.split("|").sort().join("|"), l = "food" === r && e.group ? `food:${e.group}:${i}` : `recipe:${t}:${i}`, a = n.get(l) ?? {
					id: t,
					name: e.name,
					unlock: i,
					recipeIds: []
				};
				a.recipeIds.includes(t) || a.recipeIds.push(t), n.set(l, a);
			}
			return [...n.values()].map((e) => ({
				...e,
				name: e.recipeIds.length > 1 ? e.name.replace(/^(普通|优质|卓越|完美|臻品)/, "") : e.name
			}));
		}(r)) e.some((e) => ek.has(e)) && e.forEach((e) => ek.add(e));
		let ex = new Set(w.observedUnlockedRecipeIds ?? []), ev = !1 !== w.allowCraft, eP = !1 !== w.allowFood, ew = Array.isArray(w.foodGrades) && w.foodGrades.length > 0 ? new Set(w.foodGrades) : null, eM = [], eN = new Set(), eq = [], eA = new Set(), eO = (e, t) => {
			"unverified-condition" !== t.status && "unverified-level" !== t.status || eA.has(e.id) || (eA.add(e.id), eq.push({
				id: e.id,
				name: e.name,
				unlock: t.unlock,
				status: t.status,
				kind: t.kind
			}));
		}, eB = null;
		for (let e of en ? r?.boboCakes || [] : em ? [em] : []) {
			let t = z(e.unlock, {
				observedTechLevels: f,
				playerLevel: m,
				manualConfirmedRecipeIds: ek,
				observedUnlockedRecipeIds: ex,
				recipeId: e.id
			});
			e === em && (eB = t), t.unlocked ? (eM.push({
				...e,
				kind: "bobo-feed"
			}), eN.add(e.id)) : eO(e, t);
		}
		if (ev) for (let e of r?.craftRecipes || []) {
			if (eN.has(e.id)) continue;
			let t = z(e.unlock, {
				observedTechLevels: f,
				playerLevel: m,
				enabledRecipeIds: eS,
				manualConfirmedRecipeIds: ek,
				observedUnlockedRecipeIds: ex,
				recipeId: e.id
			});
			t.unlocked ? (eM.push(e), eN.add(e.id)) : eO(e, t);
		}
		if (eP) for (let e of r?.foodRecipes || []) {
			if (eN.has(e.id) || !e.prep && ew && !ew.has(e.rarity)) continue;
			let t = z(e.unlock, {
				observedTechLevels: f,
				playerLevel: m,
				enabledRecipeIds: eS,
				manualConfirmedRecipeIds: ek,
				observedUnlockedRecipeIds: ex,
				recipeId: e.id
			});
			t.unlocked ? (eM.push(e), eN.add(e.id)) : eO(e, t);
		}
		let eG = new Set(S || []), eC = new Map(), ej = new Set(), e$ = Array.from({ length: R }, () => []), eD = Array.from({ length: R }, () => Array(F).fill(null)), eR = Array.from({ length: R }, () => Array(F).fill(null)), eK = Array.from({ length: R }, () => Array(F + 1).fill(null)), eE = Array.from({ length: R }, () => Array(F + 1).fill(null));
		for (let r = 0; r < R; r++) {
			let a = e[r], s = Z.get(a.profileId), o = !!a.profileId?.startsWith("collection-"), d = !!a.profileId?.startsWith("production-");
			if (o) eK[r][F] = H({
				slot: a,
				pet: null,
				score: 0,
				talents: [],
				activeTechs: et,
				unlockedTechIds: c,
				unlockedWorldBuffIds: p,
				playerLevel: m,
				homeCollectionData: l,
				productionData: n,
				horizonSeconds: ec,
				dailyAverage: !!en
			});
			else if (d && s) {
				let e = [];
				for (let t of eM) {
					let i = U({
						recipe: t,
						buildingId: a.buildingId,
						pet: null,
						score: 0,
						talents: [],
						activeTechs: et,
						productionData: n,
						profile: s
					});
					i && e.push({
						...i,
						recipe: t,
						stationInstanceId: a.buildingGuid || a.slotInstanceId,
						buildingName: a.buildingName,
						petGuid: null,
						petName: "空岗"
					});
				}
				eE[r][F] = e;
			}
			for (let e = 0; e < F; e++) {
				let u = t[e];
				if (ed.has(u.guid)) continue;
				let f = i?.species?.[u.speciesId];
				if (!f || a.petSizes?.length && null !== u.sizeType && !a.petSizes.includes(u.sizeType)) continue;
				let h = (a.laborIds || []).filter((e) => f.labor?.some((t) => t.id === e));
				if (!h.length) continue;
				let b = null, g = null, S = [];
				for (let e of h) {
					let t = `${u.guid}:${e}`, i = y && Object.hasOwn(y, t) ? Number(y[t]) : u.scores?.[e];
					if (!Number.isInteger(i) || !Q.has(i)) continue;
					let { talents: n } = W(u, e, I, X, f);
					(null === g || i > g) && (b = e, g = i, S = n);
				}
				if (null !== g && b) {
					if (eD[r][e] = {
						laborId: b,
						score: g
					}, eR[r][e] = S, o) eK[r][e] = H({
						slot: a,
						pet: u,
						score: g,
						talents: S,
						activeTechs: et,
						unlockedTechIds: c,
						unlockedWorldBuffIds: p,
						playerLevel: m,
						homeCollectionData: l,
						productionData: n,
						horizonSeconds: ec,
						dailyAverage: !!en
					});
					else if (d && s) {
						let t = [];
						for (let e of eM) {
							let i = U({
								recipe: e,
								buildingId: a.buildingId,
								pet: u,
								score: g,
								talents: S,
								activeTechs: et,
								productionData: n,
								profile: s
							});
							i && t.push({
								...i,
								recipe: e,
								stationInstanceId: a.buildingGuid || a.slotInstanceId,
								buildingName: a.buildingName,
								petGuid: u.guid,
								petName: u.displayName
							});
						}
						eE[r][e] = t;
					}
					k.has(e) || e$[r].push(e);
				}
			}
			if (eG.has(a.slotInstanceId) && "confirmed-empty" === a.currentStatus && eC.set(r, -1), eG.has(a.slotInstanceId) && "confirmed" === a.currentStatus && a.currentPetGuid) {
				let e = ee.get(a.currentPetGuid);
				void 0 !== e && eD[r][e] && !ej.has(e) && (eC.set(r, e), ej.add(e));
			}
		}
		let eF = Array.isArray(w.extraEmptyStations) ? w.extraEmptyStations : [], eL = [], eW = {};
		for (let e of eF) {
			let t = e.profileId || `production-${e.buildId}`, i = Z.get(t);
			if (!i) continue;
			let l = e.instanceId || `empty:${e.buildId}`, r = null != e.availableSeconds ? Number(e.availableSeconds) : ec;
			for (let t of (eW[l] = Math.max(0, Math.min(ec, r)), eM)) {
				let r = U({
					recipe: t,
					buildingId: e.buildId,
					pet: null,
					score: 0,
					talents: [],
					activeTechs: et,
					productionData: n,
					profile: i
				});
				r && eL.push({
					...r,
					recipe: t,
					stationInstanceId: l,
					buildingName: e.name || `空岗设施 #${e.buildId}`,
					petGuid: null,
					petName: "空岗"
				});
			}
		}
		let ez = [...t.filter((e, t) => !k.has(t)), ...Array.isArray(B) ? B : []], eT = e.filter((e) => "planting" === e.profileId || "watering" === e.profileId || "harvesting" === e.profileId), eU = new Map(), eH = G || new Map(), e_ = 0, eV = 0, eY = (i, l = eo, s = null) => {
			let u, c = l ? JSON.stringify(l) : "", f = c ? `${i.join(",")}#${c}` : i.join(",");
			if (!s && eU.has(f)) return eU.get(f);
			!s && e_++;
			let p = {}, m = {}, y = {}, h = {}, I = {}, S = {}, k = {}, v = [...eL], P = { ...eW }, M = [], q = {}, O = [], B = [], G = [];
			for (let l = 0; l < R; l++) {
				let r = e[l], a = i[l], s = a >= 0 ? t[a] : null;
				if (s) {
					p[s.guid] = r.slotInstanceId, m[r.slotInstanceId] = s;
					let e = eD[l][a];
					e && (y[`${s.guid}:${e.laborId}`] = eR[l][a] || [], q[r.slotInstanceId] = e.score);
				}
				if (r.profileId?.startsWith("collection-")) {
					let e = eK[l][a >= 0 ? a : F];
					if (en && e.completeBatches > 1e-7) {
						let t = {
							3: "2001",
							7: "2003",
							8: "2004",
							4: "2005",
							5: "2006",
							9: "2007"
						}[eD[l][a]?.laborId];
						M.push({
							slotInstanceId: r.slotInstanceId,
							name: r.buildingName,
							activeSeconds: e.activeSeconds,
							batchesPerDay: e.completeBatches,
							workPoints: A(e.activeSeconds, en.laborSatiety[t]),
							satietyReduction5001: e.satietyReduction5001,
							expectedPerBatch: Object.fromEntries(Object.entries(e.expectedOutputs).map(([t, i]) => [t, i / e.completeBatches]))
						});
					}
					let t = Object.entries(e.guaranteedOutputs || {});
					for (let [i, n] of (e.completeBatches > 0 && t.length > 0 && B.push(`${l}:${e.completeBatches}:${String(e.intervalSeconds || 0)}:${t.map(([e, t]) => `${e}=${t}`).join(",")}`), t)) I[i] = (I[i] || 0) + n;
					for (let [t, i] of Object.entries(e.expectedOutputs || {})) S[t] = (S[t] || 0) + i;
					for (let [t, i] of Object.entries(e.arrivalsByKey || {})) k[t] || (k[t] = []), k[t].push(...i);
					h[r.slotInstanceId] = {
						reduction: s ? e.satietyReduction5001 : 0,
						sources: s ? e.satiety5001Sources : []
					}, O.push({
						slotInstanceId: r.slotInstanceId,
						petGuid: s?.guid || null,
						kind: "collection",
						completeBatches: e.completeBatches,
						guaranteedOutputs: e.guaranteedOutputs,
						expectedOutputs: e.expectedOutputs,
						satietyReduction5001: s ? e.satietyReduction5001 : 0,
						activeEffects: e.activeEffects
					});
				} else if (r.profileId?.startsWith("production-")) {
					let e = r.buildingGuid || r.slotInstanceId, t = null != r.activeSeconds ? Math.max(0, Math.min(ec, Number(r.activeSeconds))) : ec * (Math.max(0, Math.min(24, Number(r.hoursPerDay ?? 24))) / 24);
					P[e] = t;
					let i = eE[l][a >= 0 ? a : F] || [];
					v.push(...i), G.push(`${e}@${String(t)}:${i.map((e) => `${e.recipe.id}=${String(e.effectiveSeconds)}`).join(",")}`);
					let o = !en && s ? T([...eR[l][a] || [], ...et], Z.get(r.profileId)?.conditions || {}, n) : {
						reduction: 0,
						sources: []
					};
					h[r.slotInstanceId] = o, O.push({
						slotInstanceId: r.slotInstanceId,
						stationInstanceId: e,
						petGuid: s?.guid || null,
						kind: "production",
						availableSeconds: t,
						satietyReduction5001: 0,
						activeEffects: []
					});
				} else O.push({
					slotInstanceId: r.slotInstanceId,
					petGuid: s?.guid || null,
					kind: r.profileId || "other",
					satietyReduction5001: 0,
					activeEffects: []
				});
			}
			for (let e of Object.keys(k)) k[e].sort((e, t) => e.readyAt - t.readyAt);
			let C = function({ farmSlots: e = [], assignedBySlotId: t = {}, talentsByPetGuid: i = {}, activeTechs: n = [], productionData: l, scoresBySlotId: r = {}, laborSatiety: s = {} }) {
				let d = 0, u = 0, c = 0, f = 0, p = [], m = 0, y = 0, h = 0, b = 0, g = 0, I = [];
				for (let e of n) for (let t of a(e, {})) {
					if ("1048" === t.buffId && t.params?.length) {
						let i = t.params[0] / 1e4;
						f += i, I.push({
							id: e.id,
							name: e.name,
							sourceKind: "technology",
							buffId: "1048",
							value: i
						});
					}
					"1049" === t.buffId && t.params?.length >= 2 && p.push(t.params);
				}
				for (let n of e) {
					let e = t[n.slotInstanceId] || null;
					if (!e) continue;
					let o = n.laborIds?.[0], f = r[n.slotInstanceId] ?? e.scores?.[o], p = l?.scores?.find((e) => Number(e.id) === f), S = i[`${e.guid}:${o}`] || [], k = Math.max(0, Math.min(86400, Number(n.activeSeconds ?? (n.hoursPerDay ?? 24) * 3600))), x = (e) => S.reduce((t, i) => t + a(i, { 1021: "1" }).filter((t) => t.buffId === e).reduce((e, t) => e + (Number(t.params?.[0]) || 0), 0), 0);
					if ("watering" === n.profileId) {
						for (let e of (b += A(k, s["1002"]), Number.isInteger(f) && p && Number.isFinite(p.WaterTimeReduct) && (d = Math.max(d, p.WaterTimeReduct / 1e4)), S)) for (let t of e.effects || []) if ("1023" === t.buffId && t.params?.length) {
							let i = t.params[0] / 1e4;
							u = Math.max(u, i), I.push({
								id: e.id,
								name: e.name,
								sourceKind: "talent",
								buffId: "1023",
								value: i
							});
						}
					} else if ("planting" === n.profileId) {
						for (let e of (h += A(k, s["1001"]), m = Math.max(m, ((p?.SeedRecycle || 0) + x("1011")) / 1e4), S)) for (let t of e.effects || []) if ("1013" === t.buffId && t.params?.length) {
							let i = t.params[0] / 1e4;
							c = Math.max(c, i), I.push({
								id: e.id,
								name: e.name,
								sourceKind: "talent",
								buffId: "1013",
								value: i
							});
						}
					} else "harvesting" === n.profileId && (g += A(k, s["1003"]), y = Math.max(y, ((p?.SeedHarvest || 0) + x("1037")) / 1e4));
				}
				let S = [
					d,
					u,
					c,
					f
				], k = function(e, t, i, n) {
					return Math.max(.05, Math.min(1, (1 - i - n) * o(e, t)));
				}(...S);
				return {
					growth: S,
					growRatio: k,
					totalReduction: 1 - k,
					plantingSave: Math.min(1, m),
					harvestRecovery: Math.min(1, y),
					harvestBonus: N(p.reduce((e, [t]) => e + t / 1e4, 0)) * p.reduce((e, [, t]) => e + t, 0),
					plantPoints: h,
					waterPoints: b,
					harvestPoints: g,
					activeEffects: I
				};
			}({
				farmSlots: en ? eT.filter((e) => (e.activeSeconds ?? e.hoursPerDay ?? 24) > 0) : eT,
				assignedBySlotId: m,
				talentsByPetGuid: y,
				activeTechs: et,
				productionData: n,
				scoresBySlotId: q,
				laborSatiety: en?.laborSatiety
			}), j = Math.max(0, Math.floor(Number(w.availablePlots ?? 0))), K = (Array.isArray(w.cropOptions) ? w.cropOptions : []).map((e) => {
				let t = d(Number(e.baseSeconds), C), i = Math.floor((ec + 1e-7) / t), n = null != e.maxSeeds ? Math.floor(Number(e.maxSeeds)) : 1 / 0;
				return {
					...e,
					effectiveSeconds: t,
					maxCycles: Math.min(j * i, n)
				};
			}), L = en ? {
				mode: "batch-points",
				recurring: !el,
				totalFeedPieces: 0
			} : function({ participatingPets: e, assignedSlotByPetGuid: t, slot5001BySlotId: i, feedingConfig: n, boboCake: l, foodRestoreBonus: r = 0 }) {
				let a = n?.mode || "observed-pieces", s = !!n?.recurring, o = (l?.foodRestorePoints || 25) * (1 + r), d = Number.isFinite(n?.initialSatiety) ? n.initialSatiety : 60, u = Number.isFinite(n?.minEndingSatiety) ? n.minEndingSatiety : 10, c = !!n?.apply5001InPointsMode, f = 0, p = 0, m = 0, y = 0, h = 0, b = [];
				for (let l of e) {
					let e = t[l.guid] || null, r = !!e, g = r && i[e]?.reduction || 0, I = r && i[e]?.sources || [], S = 0, k = 0, x = 0;
					if ("satiety-points" === a) {
						let t = n?.perPetPoints?.[l.guid], i = e ? n?.perSlotPoints?.[e] : null, a = r ? Number(t?.work ?? i ?? n?.defaultWorkPoints ?? 0) : Number(t?.idle ?? n?.defaultIdlePoints ?? 0), f = Math.max(0, Number.isFinite(a) ? a : 0), p = (e) => Math.ceil((s ? e : Math.max(0, e + u - d)) / o - 1e-7);
						x = p(f);
						let m = t?.reductionRemainderBps;
						k = p(!s && Number.isSafeInteger(f) && Number.isInteger(m) && m >= 0 && m < 1e4 ? function(e, t, i = 0) {
							let n = e * Math.round(1e4 * N(t)) + i;
							return {
								points: e - Math.floor(n / 1e4),
								remainderBps: n % 1e4
							};
						}(f, g, m).points : f * (1 - g)), S = c ? k : x;
					} else {
						let t = n?.perPetPieces?.[l.guid], i = e ? n?.perSlotPieces?.[e] : null, a = r ? Number(t?.work ?? i ?? n?.defaultWorkPieces ?? 0) : Number(t?.idle ?? n?.defaultIdlePieces ?? 0);
						k = S = Math.max(0, Math.round(Number.isFinite(a) ? a : 0)), x = S;
					}
					f += S, p += k, m += x, r ? y += S : h += S, b.push({
						guid: l.guid,
						displayName: l.displayName,
						working: r,
						slotInstanceId: e,
						feedPieces: S,
						minPiecesWith5001: k,
						maxPiecesUnreduced: x,
						configured5001Reduction: g,
						configured5001Sources: I
					});
				}
				return {
					mode: a,
					recurring: s,
					boboGrade: l?.grade ?? 1,
					boboKey: l?.key ?? "3:9002901",
					boboName: l?.name ?? "普通小份波波饼",
					restorePerCake: o,
					totalFeedPieces: f,
					totalMinWith5001: p,
					totalMaxUnreduced: m,
					workingFeedPieces: y,
					idleFeedPieces: h,
					perPet: b
				};
			}({
				participatingPets: ez,
				assignedSlotByPetGuid: p,
				slot5001BySlotId: h,
				feedingConfig: w.feeding,
				boboCake: em,
				foodRestoreBonus: ei
			}), W = en ? JSON.stringify([
				M,
				P,
				v.map((e) => [
					e.stationInstanceId,
					e.recipe.id,
					e.effectiveSeconds,
					!!e.petGuid,
					e.expectedYieldPerBatch,
					e.materialRefundProb,
					e.facilityRefundRates,
					e.satietyReduction5001
				]),
				C.growth,
				C.plantingSave,
				C.harvestRecovery,
				C.harvestBonus,
				C.plantPoints,
				C.waterPoints,
				C.harvestPoints,
				c
			]) : `${B.join("|")}#${G.join("|")}#${C.growth.join(":")}#${L.totalFeedPieces}`, z = s ? null : eH.get(W);
			if (z) {
				let e = new Map(v.map((e) => [`${e.stationInstanceId}:${e.recipe.id}`, e])), t = {}, i = {}, n = (z.batchesByAction || []).map((n) => {
					let l = e.get(`${n.stationInstanceId}:${n.sourceRecipeId ?? n.recipeId}`);
					if (!l) return n;
					if (l.extraOutputExpectedPerBatch > 0) for (let [e, i] of Object.entries(x({
						key: n.outputKey,
						qualityOutputs: n.qualityOutputs
					}, n.batches * l.extraOutputExpectedPerBatch))) t[e] = (t[e] || 0) + i;
					let r = $(n.ingredients || {}, l.facilityRefundRates, l.petGuid ? l.materialRefundProb : 0);
					for (let [e, t] of Object.entries(r)) i[e] = (i[e] || 0) + n.batches * t;
					return {
						...n,
						petGuid: l.petGuid,
						petName: l.petName,
						activeEffects: l.activeEffects,
						extraOutputExpected: n.batches * l.extraOutputExpectedPerBatch,
						materialRefundProb: l.materialRefundProb,
						facilityRefundRates: l.facilityRefundRates,
						refundsPerBatch: r
					};
				}), l = (z.scheduled || []).map((t) => {
					let i = e.get(`${t.stationInstanceId}:${t.recipeId}`);
					return i ? {
						...t,
						petGuid: i.petGuid,
						petName: i.petName,
						activeEffects: i.activeEffects
					} : t;
				});
				u = {
					...z,
					batchesByAction: n,
					scheduled: l,
					expectedExtraOutputs: t,
					expectedMaterialRefunds: i
				};
			} else {
				!s && eV++;
				let e = en ? {
					openingStock: w.openingStock,
					seedInputs: en.seedInputs,
					ingredientOffers: en.ingredientOffers,
					availablePlots: j,
					plots: en.fieldPlan?.available,
					farm: C,
					collections: M,
					stationActions: v,
					stationCapacities: P,
					feedCakes: r?.boboCakes,
					effectivePrices: eb,
					maxSaleUnits: ef,
					feedEfficiency: en.feedEfficiency,
					foodRestoreBonus: ei,
					ranch: l,
					fertileHarvest: en.fertileHarvest,
					cookingQualityGroups: g,
					boundedAllocation: e2,
					window: el
				} : null;
				u = e ? s ? function(e, t) {
					if (!t?.feasible || !t.dailyPlan?.cookingMixLimited) return t;
					let i = function({ stationActions: e, stationCapacities: t, effectivePrices: i, cookingQualityGroups: n }, l) {
						let r = new Map(), a = new Map(), s = new Map();
						for (let { stationInstanceId: i, effectiveSeconds: l, recipe: o } of e) {
							let e = n[o.group];
							if (!e || !o.tier || !(t[i] > 0 && l > 0) || (r.set(o.id, o), s.has(o.group))) continue;
							let d = new Set(e.scored.flatMap(({ items: e }) => Object.entries(e).filter(([e]) => Number(e) > 1).map(([, e]) => e)));
							for (let e of (s.set(o.group, d), d)) a.has(e) || a.set(e, new Set()), a.get(e).add(o.group);
						}
						let o = new Set();
						for (let e of l.batchesByAction) {
							let t = r.get(e.sourceRecipeId ?? e.recipeId);
							t && !t.prep && "bobo-feed" !== e.kind && e.batches > 1e-8 && (i[t.key]?.price > 0 || e.qualityOutputs?.some(({ key: e }) => i[e]?.price > 0)) && [...s.get(t.group)].some((e) => a.get(e).size > 1) && o.add(t.group);
						}
						return o;
					}(e, t);
					if (!i.size) return t;
					let n = D({
						...e,
						refineCookingGroups: i
					}), l = n.feasible && n.netCoins >= t.netCoins, r = l ? n : t;
					return {
						...r,
						dailyPlan: {
							...r.dailyPlan,
							cookingRefinement: {
								status: l ? "applied" : "kept-coarse",
								groups: [...i].sort(),
								gain: r.netCoins - t.netCoins
							}
						}
					};
				}(e, s) : D(e) : function({ openingStock: e = {}, collectedGuaranteed: t = {}, arrivalsByKey: i = {}, stationActions: n = [], stationCapacities: l = {}, cropOptions: r = [], availablePlotSeconds: a = 0, fixedCropHarvests: s = null, feeding: o, boboRecipeId: d, boboKey: u, effectivePrices: c = {}, maxSaleUnits: f = 1 / 0, horizonSeconds: p = 7200, nodeLimit: m = 96, packingLimits: y = null }) {
					let h = {}, g = (e, t) => {
						let i = E(t);
						i > 0 && (h[e] = (h[e] || 0) + i);
					};
					for (let [t, i] of Object.entries(e)) g(t, i);
					for (let [e, i] of Object.entries(t)) g(e, i);
					let I = {}, S = 0, k = 0;
					if (Array.isArray(s)) for (let e of s) e && e.quantity > 0 && (e.readyAt > p + 1e-7 || (g(e.key, e.quantity), I[e.key] || (I[e.key] = []), I[e.key].push({
						readyAt: Math.max(0, e.readyAt ?? 0),
						qty: E(e.quantity)
					}), S += Number(e.seedCost || 0), k += Number(e.plotSeconds || 0)));
					let x = !Array.isArray(s) && a > 0 ? r.filter((e) => e.maxCycles > 0 && e.effectiveSeconds > 0 && e.effectiveSeconds <= p + 1e-7) : [], v = new Set(Object.keys(h).filter((e) => h[e] > 0));
					for (let e of x) v.add(e.cropKey);
					let P = !0, w = [], M = new Set();
					for (; P;) {
						P = !1;
						for (let e = 0; e < n.length; e++) {
							if (M.has(e)) continue;
							let t = n[e];
							!((l[t.stationInstanceId] ?? 0) < t.effectiveSeconds - 1e-7) && Object.keys(t.recipe.ingredients || {}).every((e) => v.has(e)) && (M.add(e), w.push(t), v.has(t.recipe.key) || (v.add(t.recipe.key), P = !0));
						}
					}
					let N = o?.totalFeedPieces || 0, q = !!o?.recurring, A = E(h[u] || 0), O = q ? N : Math.max(0, N - A), B = ({ feedingInfeasible: e = !1, exact: t = !0, infeasibilityStatus: i = "infeasible" } = {}) => ({
						feasible: !1,
						feedingInfeasible: e,
						infeasibilityStatus: i,
						exact: t,
						netCoins: -1 / 0,
						grossCoins: 0,
						seedCost: S,
						totalSoldUnits: 0,
						sold: {},
						salesRows: [],
						batchesByAction: [],
						craftedBoboCount: 0,
						openingBoboUsed: 0,
						cropCycles: {},
						remainingStock: { ...h },
						expectedExtraOutputs: {},
						expectedMaterialRefunds: {},
						scheduled: [],
						plotSecondsUsed: k
					}), G = w.map((e, t) => e.recipe.id === d ? t : -1).filter((e) => e >= 0);
					if (O > 0 && 0 === G.length) return B({
						feedingInfeasible: !0,
						exact: !0,
						infeasibilityStatus: "feeding-infeasible"
					});
					let C = Number.isFinite(f), j = [...v].filter((e) => (c[e]?.price || 0) > 0).sort((e, t) => c[t].price - c[e].price || e.localeCompare(t)), D = w.map((e) => Math.floor(((l[e.stationInstanceId] ?? 0) + 1e-7) / e.effectiveSeconds)), R = w.length, K = x.length, F = j.length, L = R + K + F, W = K > 0 ? Math.max(0, Math.round(a / Math.max(1, p))) : 0, z = Array(L).fill(0);
					for (let e = 0; e < K; e++) z[R + e] = -(x[e].seedCostPerCycle || 0);
					for (let e = 0; e < F; e++) z[R + K + e] = c[j[e]].price;
					let T = [...new Set([
						...Object.keys(h),
						...w.flatMap((e) => [e.recipe.key, ...Object.keys(e.recipe.ingredients || {})]),
						...x.flatMap((e) => e.consumesStockKey ? [e.cropKey, e.consumesStockKey] : [e.cropKey]),
						...j,
						...N > 0 ? [u] : []
					])], U = [], H = [];
					for (let e of T) {
						let t = Array(L).fill(0);
						for (let i = 0; i < R; i++) {
							let n = w[i], l = n.recipe.ingredients?.[e] || 0, r = n.recipe.key === e ? n.recipe.quantity ?? 1 : 0;
							t[i] = l - r;
						}
						for (let i = 0; i < K; i++) x[i].cropKey === e && (t[R + i] -= x[i].yieldPerCycle), x[i].consumesStockKey === e && (t[R + i] += 1);
						let i = j.indexOf(e);
						i >= 0 && (t[R + K + i] = 1);
						let n = e === u ? N : 0, l = (h[e] || 0) - n;
						(t.some((e) => 0 !== e) || l < 0) && (U.push(t), H.push(l));
					}
					if (O > 0) {
						let e = Array(L).fill(0);
						for (let t of G) e[t] = -(w[t].recipe.quantity ?? 1);
						U.push(e), H.push(-O);
					}
					for (let e of [...new Set(w.map((e) => e.stationInstanceId))]) {
						let t = Array(L).fill(0);
						for (let i = 0; i < R; i++) w[i].stationInstanceId === e && (t[i] = w[i].effectiveSeconds);
						U.push(t), H.push(l[e] ?? 0);
					}
					for (let e = 0; e < R; e++) {
						let t = Array(L).fill(0);
						t[e] = 1, U.push(t), H.push(D[e]);
					}
					if (K > 0) {
						let e = Array(L).fill(0), t = Array(L).fill(0), i = !1;
						for (let n = 0; n < K; n++) {
							e[R + n] = x[n].effectiveSeconds, x[n].effectiveSeconds > p / 2 + 1e-7 && (t[R + n] = 1, i = !0);
							let l = Array(L).fill(0);
							l[R + n] = 1, U.push(l), H.push(x[n].maxCycles);
						}
						U.push(e), H.push(a), i && (U.push(t), H.push(W));
					}
					if (C) {
						let e = Array(L).fill(0);
						for (let t = 0; t < F; t++) e[R + K + t] = 1;
						U.push(e), H.push(Math.max(0, Math.floor(f)));
					}
					let J = (0, b.y)(U, H, z);
					if ("optimal" !== J.status) return B({
						feedingInfeasible: O > 0,
						exact: !0,
						infeasibilityStatus: O > 0 ? "feeding-infeasible" : "proven-infeasible"
					});
					let Q = new Map(), X = null, Z = !0, ee = (e) => e.every((e) => 1e-5 >= Math.abs(e - Math.round(e))), et = (e) => {
						let t = e.map((e) => Math.max(0, Math.round(e)));
						for (let e = 0; e < U.length; e++) {
							let i = 0;
							for (let n = 0; n < L; n++) i += U[e][n] * t[n];
							if (i > H[e] + 1e-5) return null;
						}
						let i = 0;
						for (let e = 0; e < L; e++) i += z[e] * t[e];
						return {
							x: t,
							value: i
						};
					}, ei = (t, n) => {
						if (X && n <= X.value + 1e-7) return {
							accepted: !0,
							dominated: !0
						};
						let l = ((t, n) => {
							let l = `${t.join(",")}|${n.join(",")}`;
							if (Q.has(l)) return Q.get(l);
							let r = t.some((e) => e > 0), a = K > 0 && n.some((e) => e > 0), s = new Set();
							if (r) {
								for (let e = 0; e < R; e++) if (t[e] > 0) for (let t of Object.keys(w[e].recipe.ingredients || {})) s.add(t);
							}
							let o = (e) => {
								let t = {};
								for (let [e, i] of Object.entries(I)) t[e] = i.map((e) => ({ ...e }));
								for (let [i, n] of Object.entries(e || {})) t[i] || (t[i] = []), t[i].push(...n), t[i].sort((e, t) => e.readyAt - t.readyAt);
								return t;
							};
							if (!a) {
								let n = o(null);
								if (!r) {
									let e = {
										feasible: !0,
										failKind: null,
										exactProven: !0,
										schedule: {
											allFeasible: !0,
											exactProven: !0,
											completedByActionIdx: Array(R).fill(0),
											lateByActionIdx: Array(R).fill(0),
											scheduled: [],
											stationBusyUntil: new Map()
										}
									};
									return Q.set(l, e), e;
								}
								let a = Y({
									batchActions: w,
									batchCounts: t,
									arrivalsByKey: i,
									openingStock: e,
									cropHarvestArrivals: n,
									horizonSeconds: p,
									boboRecipeId: d
								}), s = {
									feasible: a.allFeasible,
									failKind: a.allFeasible ? null : "temporal",
									exactProven: !!a.allFeasible || !!a.exactProven,
									schedule: a
								};
								return Q.set(l, s), s;
							}
							let u = r && x.some((e, t) => (n[t] || 0) > 0 && s.has(e.cropKey)), c = function(e, t, i, n, { neededCropKeys: l = null, collectAllPackings: r = !1, maxPackings: a = 16, maxStates: s = r ? 2048 : 4096 } = {}) {
								let o = [];
								for (let i = 0; i < e.length; i++) {
									let n = t[i] || 0, l = e[i];
									for (let e = 0; e < n; e++) o.push({
										idx: i,
										cropKey: l.cropKey,
										dur: l.effectiveSeconds,
										yieldPerCycle: l.yieldPerCycle
									});
								}
								if (0 === o.length) return {
									feasible: !0,
									exact: !0,
									feasibilityExact: !0,
									allPackingsExact: !0,
									binsList: [[]],
									arrivals: {},
									completedByCropIdx: e.map(() => 0)
								};
								if (i <= 0) return {
									feasible: !1,
									exact: !0,
									feasibilityExact: !0,
									allPackingsExact: !0,
									binsList: [],
									arrivals: {},
									completedByCropIdx: e.map(() => 0)
								};
								let d = [...o].sort((e, t) => t.dur - e.dur || e.idx - t.idx), u = [], c = new Set(), f = r ? Math.max(1, a) : 1, p = !1, m = (e, t = !1) => {
									let i = e.map((e) => V(e)).sort().join("|");
									return c.has(i) ? "duplicate" : t && u.length >= f ? (p = !0, "truncated") : (c.add(i), u.push(e.map((e) => e.slice())), "added");
								}, y = Array.from({ length: i }, () => []), h = Array(i).fill(n), b = !0;
								for (let e of d) {
									let t = -1, n = 1 / 0;
									for (let l = 0; l < i; l++) h[l] + 1e-7 >= e.dur && h[l] - e.dur < n && (n = h[l] - e.dur, t = l);
									if (t < 0) {
										b = !1;
										break;
									}
									y[t].push(e), h[t] -= e.dur;
								}
								if (b && m(y, !1), l && l.size > 0) {
									let e = [...o].sort((e, t) => !!l.has(t.cropKey) - !!l.has(e.cropKey) || t.dur - e.dur || e.idx - t.idx), t = Array.from({ length: i }, () => []), a = Array(i).fill(0), s = !0;
									for (let l of e) {
										let e = -1, r = 1 / 0;
										for (let t = 0; t < i; t++) a[t] + l.dur <= n + 1e-7 && a[t] < r && (r = a[t], e = t);
										if (e < 0) {
											s = !1;
											break;
										}
										t[e].push(l), a[e] += l.dur;
									}
									s && m(t, r);
								}
								let g = !1, I = !1;
								if ((!b || r) && o.length <= 16) {
									I = r;
									let e = Array.from({ length: i }, () => []), t = Array(i).fill(0), l = 0, a = (o) => {
										if (o === d.length) {
											let t = m(e, !0);
											return r ? "truncated" === t : u.length >= 1;
										}
										if (++l > s) return g = !0, !0;
										let c = d[o], f = new Set();
										for (let l = 0; l < i; l++) {
											if (t[l] + c.dur > n + 1e-7) continue;
											let i = r ? V(e[l]) : t[l];
											if (f.has(i)) continue;
											f.add(i), t[l] += c.dur, e[l].push(c);
											let s = a(o + 1);
											if (e[l].pop(), t[l] -= c.dur, s) return !0;
										}
										return !1;
									};
									a(0);
								} else (!b || r) && (g = !0);
								if (0 === u.length) {
									let t = !g;
									return {
										feasible: !1,
										exact: t,
										feasibilityExact: t,
										allPackingsExact: t,
										binsList: [],
										arrivals: {},
										completedByCropIdx: e.map(() => 0)
									};
								}
								let S = r && I && !g && !p, { arrivals: k, completedByCropIdx: x } = _(u[0], e, n, (e, t) => !!l?.has(t.cropKey) - !!l?.has(e.cropKey) || e.dur - t.dur || e.idx - t.idx);
								return {
									feasible: !0,
									exact: !0,
									feasibilityExact: !0,
									allPackingsExact: S,
									binsList: u,
									arrivals: k,
									completedByCropIdx: x
								};
							}(x, n, W, p, {
								neededCropKeys: s,
								collectAllPackings: u,
								...y || {}
							});
							if (!c.feasible) {
								let e = {
									feasible: !1,
									failKind: "crop-packing",
									exactProven: !!c.feasibilityExact,
									schedule: null
								};
								return Q.set(l, e), e;
							}
							if (!r) {
								let e = {
									feasible: !0,
									failKind: null,
									exactProven: !0,
									schedule: {
										allFeasible: !0,
										exactProven: !0,
										completedByActionIdx: Array(R).fill(0),
										lateByActionIdx: Array(R).fill(0),
										scheduled: [],
										stationBusyUntil: new Map()
									}
								};
								return Q.set(l, e), e;
							}
							if (!u) {
								let n = Y({
									batchActions: w,
									batchCounts: t,
									arrivalsByKey: i,
									openingStock: e,
									cropHarvestArrivals: o(c.arrivals),
									horizonSeconds: p,
									boboRecipeId: d
								}), r = {
									feasible: n.allFeasible,
									failKind: n.allFeasible ? null : "temporal",
									exactProven: !!n.allFeasible || !!n.exactProven,
									schedule: n
								};
								return Q.set(l, r), r;
							}
							let { profiles: f, exhaustiveOrders: m } = function(e, t, i, n, { maxPerBinPerms: l = 24, maxProfiles: r = 64 } = {}) {
								let a = [], s = new Set(), o = Math.max(1, r), d = Math.max(1, l), u = !1, c = (e, t = !1) => {
									let i = function(e, t = null) {
										return Object.keys(e).filter((e) => !t || t.has(e)).sort().map((t) => `${t}:${e[t].map((e) => `${e.readyAt}x${e.qty}`).join(",")}`).join("|");
									}(e, n);
									return !!s.has(i) || (t && a.length >= o ? (u = !0, !1) : (s.add(i), a.push(e), !0));
								}, f = [
									(e, t) => !!n.has(t.cropKey) - !!n.has(e.cropKey) || e.dur - t.dur || e.idx - t.idx,
									(e, t) => !!n.has(t.cropKey) - !!n.has(e.cropKey) || t.dur - e.dur || e.idx - t.idx,
									(e, t) => e.dur - t.dur || e.idx - t.idx,
									(e, t) => t.dur - e.dur || e.idx - t.idx
								];
								for (let n of e.binsList) for (let e of f) c(_(n, t, i, e).arrivals, !1);
								let p = e.binsList[0]?.reduce((e, t) => e + t.length, 0) ?? 0, m = !1;
								if (p > 0 && p <= 8 && e.allPackingsExact) {
									let n = (e) => {
										if (e.length <= 1) return {
											perms: [e],
											binTruncated: !1
										};
										let t = [], i = !1, n = Array(e.length).fill(!1), l = [], r = () => {
											if (l.length === e.length) {
												if (t.length >= d) {
													i = !0;
													return;
												}
												t.push(l.slice());
												return;
											}
											let a = new Set();
											for (let t = 0; t < e.length; t++) {
												if (n[t]) continue;
												let s = `${e[t].cropKey}:${e[t].dur}:${e[t].yieldPerCycle}`;
												if (!a.has(s) && (a.add(s), n[t] = !0, l.push(e[t]), r(), l.pop(), n[t] = !1, i)) return;
											}
										};
										return r(), {
											perms: t,
											binTruncated: i
										};
									};
									for (let l of e.binsList) {
										let e = l.map((e) => n(e));
										e.some((e) => e.binTruncated) && (u = !0);
										let r = e.map((e) => e.perms), s = (e, n) => {
											if (e === r.length) return void c(_(n, t, i, null).arrivals, !0);
											for (let t of r[e]) if (n.push(t), s(e + 1, n), n.pop(), u && a.length >= o) return;
										};
										if (s(0, []), u && a.length >= o) break;
									}
									m = !u;
								}
								return {
									profiles: a,
									exhaustiveOrders: m
								};
							}(c, x, p, s, y || {}), h = null, b = !0;
							for (let n of f) {
								let r = Y({
									batchActions: w,
									batchCounts: t,
									arrivalsByKey: i,
									openingStock: e,
									cropHarvestArrivals: o(n),
									horizonSeconds: p,
									boboRecipeId: d
								});
								if (r.allFeasible) {
									let e = {
										feasible: !0,
										failKind: null,
										exactProven: !0,
										schedule: r
									};
									return Q.set(l, e), e;
								}
								r.exactProven || (b = !1), (!h || r.totalLate < h.totalLate) && (h = r);
							}
							let g = {
								feasible: !1,
								failKind: "temporal",
								exactProven: !!(c.allPackingsExact && m && b),
								schedule: h
							};
							return Q.set(l, g), g;
						})(t.slice(0, R), t.slice(R, R + K));
						return l.feasible ? (X = {
							x: t,
							value: n,
							schedule: l.schedule
						}, {
							accepted: !0,
							dominated: !1
						}) : {
							accepted: !1,
							dominated: !1,
							failKind: l.failKind,
							exactProven: l.exactProven
						};
					}, en = (e) => {
						let t = w.map((t, i) => t.recipe.id === d ? Math.ceil(e[i] - 1e-6) : Math.floor(e[i] + 1e-6)), i = x.map((t, i) => Math.floor(e[R + i] + 1e-6)), n = { ...h }, r = 0, s = 0, o = 0;
						for (let e = 0; e < K; e++) {
							if (i[e] > x[e].maxCycles || (s += i[e] * x[e].effectiveSeconds) > a + 1e-7) return;
							if (x[e].effectiveSeconds > p / 2 + 1e-7 && (o += i[e]), x[e].consumesStockKey) {
								let t = x[e].consumesStockKey;
								if ((n[t] || 0) + 1e-7 < i[e]) return;
								n[t] -= i[e];
							}
							n[x[e].cropKey] = (n[x[e].cropKey] || 0) + i[e] * x[e].yieldPerCycle, r += i[e] * (x[e].seedCostPerCycle || 0);
						}
						if (K > 0 && o > W) return;
						let m = {}, y = 0;
						for (let { a: e, idx: i } of w.map((e, t) => ({
							a: e,
							idx: t
						})).sort((e, t) => (e.a.recipe.isIntermediate || e.a.recipe.prep ? 0 : e.a.recipe.id === d ? 1 : 2) - (t.a.recipe.isIntermediate || t.a.recipe.prep ? 0 : t.a.recipe.id === d ? 1 : 2) || e.idx - t.idx)) {
							let r = t[i];
							if (r <= 0) continue;
							if (r > D[i] || (m[e.stationInstanceId] = (m[e.stationInstanceId] || 0) + r * e.effectiveSeconds, m[e.stationInstanceId] > (l[e.stationInstanceId] ?? 0) + 1e-7)) return;
							for (let [t, i] of Object.entries(e.recipe.ingredients || {})) {
								if ((n[t] || 0) + 1e-7 < r * i) return;
								n[t] -= r * i;
							}
							let a = r * (e.recipe.quantity ?? 1);
							n[e.recipe.key] = (n[e.recipe.key] || 0) + a, e.recipe.id === d && (y += a);
						}
						if (y < O || (n[u] || 0) + 1e-7 < N) return;
						N > 0 && (n[u] = (n[u] || 0) - N);
						let b = C ? Math.max(0, Math.floor(f)) : 1 / 0, g = Array(F).fill(0), I = 0;
						for (let e = 0; e < F; e++) {
							let t = j[e], i = Math.min(b, E(n[t] || 0));
							i > 0 && (g[e] = i, b -= i, I += i * c[t].price);
						}
						let S = I - r;
						(!X || S > X.value + 1e-7) && ei([
							...t,
							...i,
							...g
						], S);
					}, el = (e, t) => {
						let i = (0, b.y)([...U, ...t.map((e) => e.row)], [...H, ...t.map((e) => e.bound)], z);
						"optimal" === i.status && (!X || i.value > X.value + 1e-7) && e.push({
							...i,
							constraints: t
						});
					}, er = [{
						...J,
						constraints: []
					}], ea = 0, es = !1;
					for (; er.length > 0;) {
						er.sort((e, t) => t.value - e.value);
						let e = er.shift();
						if (X && e.value <= X.value + 1e-7) continue;
						if (ee(e.x)) {
							let t = et(e.x);
							if (!t) continue;
							let i = ei(t.x, t.value);
							if (i.accepted) continue;
							if (i.exactProven || (Z = !1), ea >= m) {
								es = !0;
								break;
							}
							let n = [];
							if ("crop-packing" === i.failKind) for (let e = 0; e < K; e++) {
								let i = t.x[R + e];
								i > 0 && n.push({
									col: R + e,
									dir: "le",
									rhs: i - 1,
									revDir: "ge",
									revRhs: i
								});
							}
							else {
								let e = new Set();
								for (let i = 0; i < R; i++) {
									let l = t.x[i];
									if (l > 0) for (let t of (n.push({
										col: i,
										dir: "le",
										rhs: l - 1,
										revDir: "ge",
										revRhs: l
									}), Object.keys(w[i].recipe.ingredients || {}))) e.add(t);
								}
								for (let i = 0; i < K; i++) {
									let l = t.x[R + i];
									l > 0 && n.push({
										col: R + i,
										dir: "le",
										rhs: l - 1,
										revDir: "ge",
										revRhs: l
									}), e.has(x[i].cropKey) && l < x[i].maxCycles && n.push({
										col: R + i,
										dir: "ge",
										rhs: l + 1,
										revDir: "le",
										revRhs: l
									});
								}
								for (let i = 0; i < R; i++) {
									let l = t.x[i];
									e.has(w[i].recipe.key) && l < D[i] && n.push({
										col: i,
										dir: "ge",
										rhs: l + 1,
										revDir: "le",
										revRhs: l
									});
								}
							}
							let l = [];
							for (let t of n) {
								if (ea >= m) {
									es = !0;
									break;
								}
								let i = Array(L).fill(0);
								i[t.col] = "le" === t.dir ? 1 : -1;
								let n = "le" === t.dir ? t.rhs : -t.rhs;
								el(er, [
									...e.constraints,
									...l,
									{
										row: i,
										bound: n
									}
								]), ea++;
								let r = Array(L).fill(0);
								r[t.col] = "le" === t.revDir ? 1 : -1;
								let a = "le" === t.revDir ? t.revRhs : -t.revRhs;
								l.push({
									row: r,
									bound: a
								});
							}
							if (es) break;
							continue;
						}
						if (en(e.x), X && e.value <= X.value + 1e-7) continue;
						if (ea >= m) {
							es = !0;
							break;
						}
						let t = -1, i = 1e-5;
						for (let n = 0; n < L; n++) {
							let l = Math.abs(e.x[n] - Math.round(e.x[n]));
							if (l > i && (i = l, t = n, n < R + K && l > .2)) break;
						}
						if (!(t < 0)) for (let i of [1, -1]) {
							let n = Array(L).fill(0);
							n[t] = i;
							let l = 1 === i ? Math.floor(e.x[t]) : -Math.ceil(e.x[t]);
							el(er, [...e.constraints, {
								row: n,
								bound: l
							}]), ea++;
						}
					}
					let eo = es || er.some((e) => !X || e.value > X.value + 1e-7);
					if (!X) {
						let e = !eo && Z, t = O > 0 && e;
						return B({
							feedingInfeasible: t,
							exact: e,
							infeasibilityStatus: t ? "feeding-infeasible" : e ? "proven-infeasible" : "search-exhausted"
						});
					}
					let ed = {
						x: X.x,
						exact: !eo
					}, eu = X.schedule, ec = Z, ef = ed.x.slice(0, R), ep = ed.x.slice(R, R + K), em = ed.x.slice(R + K), ey = { ...h }, eh = {}, eb = 0, eg = 0;
					for (let e = 0; e < K; e++) {
						let t = ep[e];
						if (t <= 0) continue;
						let i = x[e];
						i.consumesStockKey && (ey[i.consumesStockKey] = (ey[i.consumesStockKey] || 0) - t);
						let n = i.seedId ?? i.cropKey, l = eh[n];
						l ? (l.cycles += t, l.quantity += t * i.yieldPerCycle, l.plotSeconds += t * i.effectiveSeconds, l.seedCost += t * (i.seedCostPerCycle || 0), i.consumesStockKey ? l.bagSeedsUsed = (l.bagSeedsUsed || 0) + t : l.shopSeedsBought = (l.shopSeedsBought || 0) + t) : eh[n] = {
							seedId: i.seedId ?? null,
							cropKey: i.cropKey,
							cropName: i.cropName ?? i.cropKey,
							cycles: t,
							quantity: t * i.yieldPerCycle,
							plotSeconds: t * i.effectiveSeconds,
							seedCost: t * (i.seedCostPerCycle || 0),
							bagSeedsUsed: i.consumesStockKey ? t : 0,
							shopSeedsBought: i.consumesStockKey ? 0 : t
						}, ey[i.cropKey] = (ey[i.cropKey] || 0) + t * i.yieldPerCycle, eb += t * (i.seedCostPerCycle || 0), eg += t * i.effectiveSeconds;
					}
					let eI = [], eS = {}, ek = {}, ex = 0;
					for (let e = 0; e < R; e++) {
						let t = ef[e];
						if (t <= 0) continue;
						let i = w[e];
						for (let [e, n] of Object.entries(i.recipe.ingredients || {})) ey[e] = (ey[e] || 0) - t * n;
						let n = $(i.recipe.ingredients || {}, i.facilityRefundRates, i.petGuid ? i.materialRefundProb : 0);
						for (let [e, i] of Object.entries(n)) ek[e] = (ek[e] || 0) + t * i;
						let l = t * (i.recipe.quantity ?? 1);
						ey[i.recipe.key] = (ey[i.recipe.key] || 0) + l, i.recipe.id === d && (ex += l), i.extraOutputExpectedPerBatch > 0 && (eS[i.recipe.key] = (eS[i.recipe.key] || 0) + t * i.extraOutputExpectedPerBatch), eI.push({
							recipeId: i.recipe.id,
							recipeName: i.recipe.name,
							outputKey: i.recipe.key,
							kind: i.recipe.kind || (i.recipe.id === d ? "bobo-feed" : "craft"),
							stationInstanceId: i.stationInstanceId,
							buildingName: i.buildingName,
							petGuid: i.petGuid,
							petName: i.petName,
							batches: t,
							produced: l,
							effectiveSeconds: i.effectiveSeconds,
							totalSeconds: t * i.effectiveSeconds,
							ingredients: i.recipe.ingredients,
							activeEffects: i.activeEffects,
							extraOutputExpected: t * i.extraOutputExpectedPerBatch,
							materialRefundProb: i.materialRefundProb,
							facilityRefundRates: i.facilityRefundRates,
							refundsPerBatch: n
						});
					}
					N > 0 && (ey[u] = (ey[u] || 0) - N);
					let ev = {}, eP = [], ew = 0, eM = 0;
					for (let e = 0; e < F; e++) {
						let t = em[e];
						if (t <= 0) continue;
						let i = j[e], n = c[i], l = t * n.price;
						ev[i] = t, ey[i] = (ey[i] || 0) - t, ew += l, eM += t, eP.push({
							key: i,
							quantity: t,
							unitPrice: n.price,
							priceSource: n.source,
							revenue: l
						});
					}
					eP.sort((e, t) => t.revenue - e.revenue || e.key.localeCompare(t.key));
					let eN = {};
					for (let [e, t] of Object.entries(ey)) {
						let i = 1e-6 > Math.abs(t) ? 0 : Number(t.toFixed(4));
						i > 0 && (eN[e] = i);
					}
					let eq = S + eb, eA = Number((ew - eq).toFixed(4));
					return {
						feasible: !0,
						feedingInfeasible: !1,
						infeasibilityStatus: null,
						exact: ed.exact && ec && eu.allFeasible,
						netCoins: eA,
						grossCoins: Number(ew.toFixed(4)),
						seedCost: Number(eq.toFixed(4)),
						totalSoldUnits: eM,
						sold: ev,
						salesRows: eP,
						batchesByAction: eI,
						craftedBoboCount: ex,
						openingBoboUsed: q ? 0 : Math.min(A, N),
						cropCycles: eh,
						remainingStock: eN,
						expectedExtraOutputs: eS,
						expectedMaterialRefunds: ek,
						scheduled: eu.scheduled,
						plotSecondsUsed: k + eg
					};
				}({
					openingStock: w.openingStock || {},
					collectedGuaranteed: I,
					arrivalsByKey: k,
					stationActions: v,
					stationCapacities: P,
					cropOptions: K,
					availablePlotSeconds: j * ec,
					fixedCropHarvests: w.fixedCropHarvests ?? null,
					feeding: L,
					boboRecipeId: ey,
					boboKey: eh,
					effectivePrices: eb,
					maxSaleUnits: ef,
					horizonSeconds: ec,
					nodeLimit: w.milpNodeLimit ?? 96,
					packingLimits: w.packingLimits ?? null
				}), s || eH.set(W, u);
			}
			if (en) for (let e of (L = {
				...L,
				totalFeedPieces: u.dailyPlan?.feedPieces || 0
			}, O)) {
				if ("collection" !== e.kind) continue;
				let t = u.dailyPlan?.collection.find((t) => t.slotInstanceId === e.slotInstanceId);
				e.completeBatches = t?.batches || 0;
			}
			let U = new Map();
			for (let e of u.batchesByAction || []) e.batches > 0 && (U.has(e.stationInstanceId) || U.set(e.stationInstanceId, []), U.get(e.stationInstanceId).push(e));
			for (let e of O) {
				if ("production" !== e.kind) continue;
				let t = U.get(e.stationInstanceId) || [];
				if (0 === t.length) {
					e.activeEffects = [], e.satietyReduction5001 = 0;
					continue;
				}
				let i = new Map();
				for (let e of t) for (let t of e.activeEffects || []) {
					let e = `${t.sourceKind}:${t.id}:${t.buffId}`;
					i.has(e) || i.set(e, t);
				}
				e.activeEffects = [...i.values()], e.satietyReduction5001 = en ? Math.min(1, [...i.values()].filter((e) => "5001" === e.buffId).reduce((e, t) => e + t.value, 0)) : e.petGuid && h[e.slotInstanceId]?.reduction || 0;
			}
			let H = 0, J = 0, Q = 0;
			for (let n = 0; n < R; n++) i[n] >= 0 && (J++, eu.has(Z.get(e[n].profileId)?.conditions?.["2021"]) && Q++, "confirmed" === e[n].currentStatus && e[n].currentPetGuid === t[i[n]].guid && H++);
			let X = {
				assign: [...i],
				feasible: u.feasible,
				feedingInfeasible: u.feedingInfeasible,
				infeasibilityStatus: u.infeasibilityStatus ?? null,
				exactAllocation: u.exact,
				netCoins: u.netCoins,
				grossCoins: u.grossCoins,
				seedCost: u.seedCost,
				keptCurrent: H,
				workingCount: J,
				optionalStationWorkerCount: Q,
				feeding: L,
				farmMod: C,
				collectedGuaranteed: I,
				collectedExpected: S,
				slotDetails: O,
				allocation: u
			};
			return s || eU.set(f, X), X;
		}, eJ = Array.from({ length: R }, (e, t) => eC.has(t) ? [eC.get(t)] : [-1, ...e$[t].filter((e) => !ej.has(e))]), eQ = 1;
		for (let e = 0; e < R && !((eQ *= eJ[e].length) > q + 1); e++);
		let eX = null, eZ = !1, e0 = !0, e1 = !1, e3 = !0, e4 = !1, e2 = !!(en && eQ > q && (R >= 14 || F >= 64)), e5 = () => "u" > typeof performance ? performance.now() : Date.now(), e6 = e5(), e9 = () => e2 && (eV >= 100 || e5() - e6 >= 11e3), e8 = (e) => {
			if (e) {
				var t;
				e4 = !0, e.exactAllocation || (e0 = !1), e.feasible || ("search-exhausted" !== e.infeasibilityStatus && e.exactAllocation ? "feeding-infeasible" !== e.infeasibilityStatus && (e3 = !1) : (e1 = !0, e3 = !1)), t = eX, e && (!t || (e.feasible !== t.feasible ? e.feasible : (!!e.feasible || !!t.feasible) && (Math.abs(e.netCoins - t.netCoins) > 1e-6 ? e.netCoins > t.netCoins : en && e.optionalStationWorkerCount !== t.optionalStationWorkerCount ? e.optionalStationWorkerCount < t.optionalStationWorkerCount : e.keptCurrent !== t.keptCurrent ? e.keptCurrent > t.keptCurrent : e.feeding.totalFeedPieces !== t.feeding.totalFeedPieces ? e.feeding.totalFeedPieces < t.feeding.totalFeedPieces : e.workingCount < t.workingCount))) && (eX = e), e2 && e_ % 12 == 0 && C?.({
					stage: "joint-search",
					checked: e_
				});
			}
		};
		if (C && C({ stage: "solving" }), eQ <= q) {
			eZ = !0;
			let e = new Set(ej), t = Array(R).fill(-1);
			for (let [e, i] of eC.entries()) t[e] = i;
			let i = (n) => {
				if (n === R) return void e8(eY(t));
				if (eC.has(n)) return void i(n + 1);
				for (let l of eJ[n]) if (l >= 0) {
					if (e.has(l)) continue;
					e.add(l), t[n] = l, i(n + 1), e.delete(l), t[n] = -1;
				} else t[n] = -1, i(n + 1);
			};
			i(0);
		} else if (Number.isInteger(O) && O >= 0 && O < F && M?.length > 0) {
			eZ = !1;
			let e = [...M[0]];
			e8(eY(e));
			for (let t = 0; t < R; t++) {
				if (eC.has(t) || !e$[t].includes(O)) continue;
				let i = e[t], n = [...e];
				if (n[t] = O, e8(eY(n)), i >= 0) for (let e = 0; e < R; e++) {
					if (e === t || eC.has(e) || !e$[e].includes(i)) continue;
					let l = [...n];
					l[e] = i, e8(eY(l));
				}
			}
		} else {
			eZ = !1;
			let i = Array.from({ length: R }, (i, n) => {
				if (eC.has(n)) return [eC.get(n)];
				let l = e$[n].filter((e) => !ej.has(e)), r = new Map();
				for (let e of l) {
					let i = eD[n][e]?.score ?? 0, l = (eR[n][e] || []).map((e) => e.id).sort().join("+"), a = w.feeding?.perPetPieces?.[t[e].guid]?.work ?? w.feeding?.perPetPoints?.[t[e].guid]?.work ?? "default", s = en ? "" : w.feeding?.perPetPoints?.[t[e].guid]?.reductionRemainderBps ?? "", o = `${l}|${a}|${s}`;
					r.has(o) || r.set(o, []), r.get(o).push({
						p: e,
						sc: i
					});
				}
				let a = new Set();
				if ("confirmed" === e[n].currentStatus && e[n].currentPetGuid) {
					let t = ee.get(e[n].currentPetGuid);
					void 0 !== t && l.includes(t) && a.add(t);
				}
				for (let e of r.values()) for (let t of (e.sort((e, t) => t.sc - e.sc || e.p - t.p), e.slice(0, 3))) a.add(t.p);
				return [...a];
			}), n = [], l = Array(R).fill(-1);
			for (let [e, t] of eC.entries()) l[e] = t;
			n.push(l);
			let r = [...l], a = new Set(ej);
			for (let t = 0; t < R; t++) if (!eC.has(t) && "confirmed" === e[t].currentStatus && e[t].currentPetGuid) {
				let i = ee.get(e[t].currentPetGuid);
				void 0 !== i && !a.has(i) && e$[t].includes(i) && (r[t] = i, a.add(i));
			}
			n.push(r);
			let s = [...l], o = new Set(ej);
			for (let e = 0; e < R; e++) {
				if (eC.has(e)) continue;
				let t = [...i[e]].filter((e) => !o.has(e)).sort((t, i) => (eD[e][i]?.score ?? 0) - (eD[e][t]?.score ?? 0) || t - i)[0];
				void 0 !== t && (s[e] = t, o.add(t));
			}
			n.push(s);
			let d = (t) => e[t].profileId?.startsWith("collection-") ? 0 : [
				"planting",
				"watering",
				"harvesting"
			].includes(e[t].profileId) ? 1 : e[t].profileId?.startsWith("production-") ? 2 : 3, u = Array.from({ length: R }, (e, t) => t).sort((e, t) => d(e) - d(t) || e - t), c = e2 ? i.map((e, t) => e.filter((e) => e >= 0).map((e) => {
				let i, n;
				return {
					p: e,
					value: (i = eD[t][e]?.score ?? 0, (n = eK[t][e]) ? Object.entries(n.expectedOutputs || {}).reduce((e, [t, i]) => e + i * Math.max(1, eb[t]?.price || 0), 0) + 100 * (n.satietyReduction5001 || 0) : i)
				};
			}).sort((e, t) => t.value - e.value || e.p - t.p).map((e) => e.p)) : i;
			if (en) {
				let e = (e) => e.map((e, t) => eC.has(t) || 2 !== d(t) ? e : -1);
				if (n.push(e(r), e(s)), e2) {
					let e = [...l], t = new Set(ej);
					for (let i of u) {
						if (d(i) >= 2 || eC.has(i)) continue;
						let n = c[i].find((e) => !t.has(e));
						void 0 !== n && (e[i] = n, t.add(n));
					}
					for (let i of u) {
						let n = r[i];
						3 !== d(i) || eC.has(i) || !(n >= 0) || t.has(n) || (e[i] = n, t.add(n));
					}
					n.push(e);
				}
			}
			for (let e of M || []) Array.isArray(e) && e.length === R && e.every((e, t) => eC.has(t) ? e === eC.get(t) : -1 === e || e >= 0 && e < F && !ej.has(e) && e$[t].includes(e)) && n.push([...e]);
			for (let e of n) e8(eY(e));
			let f = !0, p = 0, m = e2 ? 3 : R >= 10 ? 6 : 10;
			e: for (; f && p < m && eX && !e9();) {
				f = !1, p++;
				let e = [...eX.assign], t = new Set(e.filter((e) => e >= 0));
				for (let i of u) {
					if (eC.has(i)) continue;
					let n = e[i];
					if (e2 && 3 === d(i)) continue;
					let l = e2 ? c[i].filter((e) => e !== n && !t.has(e)).slice(0, 2 === d(i) ? 2 : 4) : c[i];
					for (let r of n >= 0 ? [-1, ...l] : l) {
						if (r === n || r >= 0 && t.has(r)) continue;
						let l = [...e];
						l[i] = r;
						let a = eX;
						if (e8(eY(l)), eX !== a && (f = !0), e9()) break e;
					}
				}
				if (!f) {
					for (let t = 0; t < R; t++) if (!eC.has(t) && (!e2 || 3 !== d(t))) for (let i = t + 1; i < R; i++) {
						if (eC.has(i) || e2 && (3 === d(i) || d(t) !== d(i))) continue;
						let n = e[t], l = e[i];
						if (n === l) continue;
						let r = -1 === n || e$[i].includes(n), a = -1 === l || e$[t].includes(l);
						if (!r || !a) continue;
						let s = [...e];
						s[t] = l, s[i] = n;
						let o = eX;
						if (e8(eY(s)), eX !== o && (f = !0), e9()) break e;
					}
				}
			}
		}
		let e7 = !(er && (null === es.observedCount || es.unknown > 0)), te = er ? new Set(es.reservedGuids) : null, tt = Array(R).fill(-1), ti = new Set();
		for (let t = 0; t < R; t++) {
			let i = e[t];
			if ("confirmed-empty" === i.currentStatus) tt[t] = -1;
			else if ("confirmed" === i.currentStatus && i.currentPetGuid) {
				let e = ee.get(i.currentPetGuid);
				if (void 0 === e || ti.has(i.currentPetGuid) || te?.has(i.currentPetGuid) || !eD[t][e]) {
					e7 = !1;
					break;
				}
				ti.add(i.currentPetGuid), tt[t] = e;
			} else {
				e7 = !1;
				break;
			}
		}
		let tn = e7 ? eY(tt, es) : null, tl = e7 && tn?.feasible ? tn.netCoins : null, tr = {};
		if (eX?.feasible) {
			let t = new Set(eX.assign.filter((e) => e >= 0));
			for (let i = 0; i < R; i++) {
				if (eX.assign[i] >= 0) continue;
				let n = e[i];
				if (-1 === eC.get(i)) {
					tr[n.slotInstanceId] = "这处岗位已锁定空岗";
					continue;
				}
				let l = e$[i].filter((e) => !t.has(e) && !ej.has(e));
				if (!l.length) {
					tr[n.slotInstanceId] = "无满足工种与评分条件的空闲奇波";
					continue;
				}
				let r = [...l].sort((e, t) => (eD[i][t]?.score ?? 0) - (eD[i][e]?.score ?? 0))[0], a = [...eX.assign];
				a[i] = r;
				let s = e2 ? eU.get(a.join(",")) : eY(a);
				if (!s) {
					tr[n.slotInstanceId] = "当前日均方案未使用这个岗位";
					continue;
				}
				s.feasible || "feeding-infeasible" !== s.infeasibilityStatus ? s.feasible || "search-exhausted" !== s.infeasibilityStatus && s.exactAllocation ? s.feasible ? s.feeding.totalFeedPieces > eX.feeding.totalFeedPieces && s.netCoins < eX.netCoins - 1e-6 ? tr[n.slotInstanceId] = Number.isFinite(ef) && eX.allocation.totalSoldUnits >= ef ? "受本次销售件数上限约束，上岗耗饼机会成本高于估算收益" : en ? "上岗消耗的供食机会成本高于日均增收" : "上岗耗饼机会成本高于本期估算增产净收益" : Number.isFinite(ef) && eX.allocation.totalSoldUnits >= ef ? tr[n.slotInstanceId] = en ? "日均销售件数上限已用满" : "销售件数额度已满，增产无法在本期售出" : n.profileId?.startsWith("production-") ? tr[n.slotInstanceId] = en ? "空岗也能完成所需日均批次，无需派驻" : "空岗即可在截止前完成所需批次，无需派驻" : tr[n.slotInstanceId] = "上岗增产受下游工时或配比限制，净硬币未高于空岗" : tr[n.slotInstanceId] = "已证上岗后在截止时间内无可行排程" : tr[n.slotInstanceId] = en ? "上岗试算未取得可核对的日均解" : "上岗探测时序/装箱搜索预算耗尽，未在预算内找到可行排程（不代表供食不足）" : tr[n.slotInstanceId] = "已证上岗后波波饼或农田供食不足，无法自给";
			}
		}
		let ta = !1, ts = eo, to = null;
		if (er && eX?.feasible) {
			var td, tu;
			let e, i, n, l, r, a, s, o, d, u = new Set([...eX.assign.filter((e) => e >= 0).map((e) => t[e].guid), ...[...k].map((e) => t[e]?.guid)]), c = null;
			for (let { ranch: f, members: p } of (e = K(td = en.ranch, tu = [...t, ...B], u, eb, null), i = td.recommendation, n = new Set(tu.filter((e) => "capture-candidate" !== e.source).map((e) => e.guid)), l = new Set(Object.values(e.members).flat().map((e) => e.guid)), s = (a = (r = (e) => Object.entries(e).reduce((e, [t, i]) => e + i * (eb[t]?.price ?? 0), 0))(e.ranch.baseOutputs)) / i.baseFactor, o = (i.candidates ?? []).flatMap((e) => {
				if (!n.has(e.guid) || u.has(e.guid)) return [];
				let t = l.has(e.guid), o = t ? K(td, tu, u, eb, e) : null, d = o ? r(o.ranch.baseOutputs) : a, c = (o ? d / i.baseFactor : s) * e.bonusFactor;
				return [{
					p: e,
					net: c - (a - d),
					gross: c,
					displaced: t,
					option: o
				}];
			}), d = (e, t) => t.net - e.net || e.p.staffedPoints - t.p.staffedPoints || t.p.score - e.p.score, o.sort(d), [e, ...[...new Set([
				o.find((e) => e.p.guid === i.caretakerGuid),
				o[0],
				o.filter((e) => !e.displaced).sort(d)[0],
				[...o].sort((e, t) => t.net / Math.max(1e-6, t.p.staffedPoints) - e.net / Math.max(1e-6, e.p.staffedPoints) || d(e, t))[0],
				[...o].sort((e, t) => t.gross - e.gross || d(e, t))[0],
				[...o].sort((e, t) => e.p.staffedPoints - t.p.staffedPoints || d(e, t))[0]
			])].filter(Boolean).map((e) => e.option ?? K(td, tu, u, eb, e.p))])) {
				let e = eY(eX.assign, f), t = e.allocation?.dailyPlan?.ranch;
				e.feasible && t && (!f.caretaker || !(t.staffedShare <= 1e-7)) && (!c || e.netCoins > c.netCoins + 1e-6) && (c = e, ts = f, to = p);
			}
			c && c.netCoins >= eX.netCoins - 1e-6 ? eX = c : (ta = !0, ts = eo, to = null);
		}
		if (en && null === O && eX?.feasible && eX.allocation.dailyPlan?.cookingMixLimited && (C?.({ stage: "cooking-refinement" }), eX = eY(eX.assign, ts, eX.allocation)), to) {
			let { allocation: e } = eX, { dailyPlan: t } = e;
			eX = {
				...eX,
				allocation: {
					...e,
					dailyPlan: {
						...t,
						ranch: {
							...t.ranch,
							members: to
						}
					}
				}
			};
		}
		let tc = e7 && null !== tl && eX?.feasible ? Number((eX.netCoins - tl).toFixed(4)) : null, tf = "u" > typeof performance ? performance.now() : Date.now(), tp = e0 && !!eX?.exactAllocation, tm = eZ && tp && !er, ty = tm ? "exact" : er && eZ && tp ? "work-then-ranch" : eZ || tp ? eZ ? "temporal-or-packing-limited" : "assignment-space-pruned" : "both-limited", th = null, tb = !1;
		if (!eX?.feasible) {
			let e = !er && eZ && e4 && e0 && !e1;
			e && e3 ? (th = "feeding-infeasible", tb = !0) : (th = e ? "proven-infeasible" : "search-exhausted", tb = !1);
		}
		let tg = "exact" === ty ? `已穷举全部 ${e_} 种可行派工并验证整批时序队列（全局精确解）` : "assignment-space-pruned" === ty ? `派工组合空间超过穷举阈值（理论空间 > ${q}），采用帕累托剪枝 + 多起点局部搜索（实测评估 ${e_} 种派工）` : "temporal-or-packing-limited" === ty ? `全部 ${e_} 种可行派工已遍历，但内层时序排程/农田装箱受搜索预算或非穷举校验限制（近似解）` : `派工空间超过穷举阈值且内层时序/装箱搜索受限（实测评估 ${e_} 种派工，近似解）`;
		return {
			feasible: !!eX?.feasible,
			feedingInfeasible: tb,
			infeasibilityStatus: th,
			optimality: tm ? "exact" : "approximate",
			optimalityReason: ty,
			optimalityNote: (el ? `按期初库存、截至指定时间的设施工时和物料净变化估算，已比较 ${e_} 组排班。未推演加工或供食的逐批时序，也不保证全局最优。` : en ? `按日均连续产量与当前售价求解，已评估 ${e_} 次${e2 ? "（大存档限时近似搜索）" : eZ ? "" : "（排班组合过多，采用近似搜索）"}；${er ? "先排其他工位，再比较牧场照料和放牧方案；" : ""}不是单日整批排程。` : tg) + (ta ? "牧场重算未得到可核对的结果，本方案不计牧场产出与照料消耗。" : ""),
			objective: el ? "inventory-window-net" : en ? "daily-net" : "window-net",
			horizonSeconds: ec,
			maxSaleUnits: Number.isFinite(ef) ? ef : null,
			saleBonus35: !!w.saleBonus35,
			netCoins: eX?.feasible ? eX.netCoins : 0,
			grossCoins: eX?.feasible ? eX.grossCoins : 0,
			seedCost: eX?.feasible ? eX.seedCost : 0,
			currentComparable: e7,
			currentNetCoins: tl,
			swapNetCoinDelta: tc,
			bestAssign: eX?.assign || Array(R).fill(-1),
			feeding: eX?.feeding || null,
			farmMod: eX?.farmMod || null,
			collectedGuaranteed: eX?.collectedGuaranteed || {},
			collectedExpected: eX?.collectedExpected || {},
			slotDetails: eX?.slotDetails || [],
			emptyReasonsBySlotId: tr,
			allocation: eX?.allocation || null,
			outsideProtectedCount: k.size,
			outsideOccupancyByPetGuid: Object.fromEntries(v.entries()),
			includeOutsideOccupied: P,
			unverifiedRecipes: eq,
			unverifiedRecipeCount: eq.length,
			boboCraftUnlock: eB,
			evaluatedAssignments: e_,
			solveMs: Number((tf - j).toFixed(2))
		};
	}
	function Q(e) {
		return "number" == typeof e && Number.isFinite(e) ? BigInt(Math.round(1e6 * e)) : 0n;
	}
	function X(e) {
		return Array(e).fill(0n);
	}
	function Z(e, t) {
		let i = Array(e.length);
		for (let n = 0; n < e.length; n++) i[n] = e[n] + t[n];
		return i;
	}
	function ee(e, t, i = e.length) {
		for (let n = 0; n < i; n++) {
			if (e[n] < t[n]) return -1;
			if (e[n] > t[n]) return 1;
		}
		return 0;
	}
	function et({ slot: e, individual: t, assignmentIndex: i, productionData: n, homeCollectionData: l, unlockedTechIds: a, unlockedWorldBuffIds: o, playerLevel: d, manualScoreOverrides: f, manualTalentOverrides: m, validScores: y, talentsById: h, profilesById: b }) {
		let g = b.get(e.profileId);
		if (!g) return null;
		let I = Math.max(0, Math.min(24, Number(e.hoursPerDay ?? 24))), S = (n.technology || []).filter((e) => a.includes(e.id) && s(e, d)), k = (n.technology || []).filter((e) => a.includes(e.id) && !s(e, d)), x = (n.worldBuildings || []).filter((e) => o.includes(e.id)), v = Array.isArray(e.worldIds) && e.worldIds.length ? [...new Set([...o, ...e.worldIds])] : o;
		if (!t) {
			if ("hatching" === e.profileId) {
				let t = u(n, 1, {
					...g.conditions,
					2023: String(e.element || "1")
				}, [...S, ...x], !1);
				if (!t) return null;
				let i = t.baseSeconds / t.finalSeconds;
				return {
					eligible: !0,
					empty: !0,
					activeWorking: !0,
					kind: "hatching",
					laborId: "9",
					score: 0,
					scoreSource: "empty",
					talent: null,
					multiplier: i,
					comparableMultiplier: i,
					finalSeconds: t.finalSeconds,
					baseSeconds: t.baseSeconds,
					secondsSaved: t.secondsSaved,
					probability: null,
					primaryMaterialKey: null,
					primaryPerDay: null,
					primaryWholeBatchPerDay: null,
					materials: {},
					rows: [],
					activeEntries: t.active.map((e) => ({
						id: e.id,
						name: e.name,
						sourceKind: e.sourceKind || "talent"
					})),
					ignoredEntries: t.ignored.map((e) => ({
						id: e.id,
						name: e.name
					})),
					lockedTechs: k.map((e) => ({
						id: e.id,
						name: e.name,
						requiredPlayerLevel: e.requiredPlayerLevel
					})),
					otherEffects: r(g, t.effects || [])
				};
			}
			if (e.profileId.startsWith("collection-")) {
				let t = e.facilityId || e.profileId.slice(11), i = l.facilities.find((e) => e.id === t), n = i ? p(l, t, {
					enabled: !0,
					working: !1,
					hoursPerDay: e.hoursPerDay ?? 24,
					technologyIds: a,
					worldIds: v
				}, d) : null, r = e.primaryProductKey || i?.products?.[0]?.key || null, s = {};
				if (n && n.rows.length > 0) for (let e of n.rows) s[e.key] = {
					perDay: 0,
					wholeBatchPerDay: 0,
					basePerDay: e.basePerDay,
					worldPerDay: e.worldPerDay,
					technologyPerDay: e.technologyPerDay
				};
				else r && (s[r] = {
					perDay: 0,
					wholeBatchPerDay: 0,
					basePerDay: 0
				});
				return {
					eligible: !0,
					empty: !0,
					activeWorking: !1,
					kind: "collection",
					laborId: e.laborIds[0] || "",
					score: 0,
					scoreSource: "empty",
					talent: null,
					multiplier: 0,
					comparableMultiplier: 0,
					finalSeconds: null,
					baseSeconds: null,
					secondsSaved: null,
					probability: null,
					primaryMaterialKey: r,
					primaryPerDay: 0,
					primaryWholeBatchPerDay: 0,
					materials: s,
					rows: n ? n.rows : [],
					activeEntries: [],
					ignoredEntries: [],
					lockedTechs: n ? n.locked.map((e) => ({
						id: e.id,
						name: e.name,
						requiredPlayerLevel: e.requiredPlayerLevel
					})) : [],
					otherEffects: []
				};
			}
			let t = "probability" === g.mode;
			return {
				eligible: !0,
				empty: !0,
				activeWorking: !1,
				kind: t ? "probability" : "production",
				laborId: e.laborIds[0] || "",
				score: 0,
				scoreSource: "empty",
				talent: null,
				multiplier: t ? null : 0,
				comparableMultiplier: 0,
				finalSeconds: null,
				baseSeconds: e.baseSeconds || null,
				secondsSaved: null,
				probability: t ? 0 : null,
				primaryMaterialKey: null,
				primaryPerDay: null,
				primaryWholeBatchPerDay: null,
				materials: {},
				rows: [],
				activeEntries: [],
				ignoredEntries: [],
				lockedTechs: [],
				otherEffects: []
			};
		}
		let P = i.species[t.speciesId];
		if (!P) return {
			eligible: !1,
			reason: "unknown-species"
		};
		if (Array.isArray(e.petSizes) && e.petSizes.length > 0 && !e.petSizes.includes(P.sizeType)) return {
			eligible: !1,
			reason: "size-mismatch"
		};
		let w = e.laborIds.filter((e) => P.labor.some((t) => t.id === e));
		if (!w.length) return {
			eligible: !1,
			reason: "labor-mismatch"
		};
		let M = null, N = [];
		for (let i of w) {
			let { score: s, source: o } = function(e, t, i, n) {
				let l = `${e.guid}:${t}`;
				if (i && Object.hasOwn(i, l)) {
					let e = Number(i[l]);
					if (Number.isInteger(e) && n.has(e)) return {
						score: e,
						source: "manual"
					};
				}
				let r = e.scores?.[t];
				return Number.isInteger(r) && n.has(r) ? {
					score: r,
					source: "manual" === e.source ? "manual" : "observed"
				} : {
					score: null,
					source: "missing"
				};
			}(t, i, f, y);
			if (null === s) {
				N.push(i);
				continue;
			}
			let { talents: b, source: w } = W(t, i, m, h, P), q = b.find((e) => e.effects?.some((e) => e.buffId === g.buffId || "2004" === e.buffId)) || b[0] || null;
			if (e.profileId.startsWith("collection-")) {
				let t = e.facilityId || e.profileId.slice(11), u = p(l, t, {
					workerId: P.id,
					score: s,
					talentId: q?.id || "",
					technologyIds: a,
					worldIds: v,
					hoursPerDay: I,
					working: !0,
					enabled: !0
				}, d);
				if (!u || !u.rows.length) continue;
				let f = e.primaryProductKey || u.facility.products[0]?.key || u.rows[0].key, m = u.rows.find((e) => e.key === f) || u.rows[0];
				if (!m || m.unsupported) continue;
				let y = I / 24, h = m.basePerDay * y, g = h > 0 ? m.perDay / h : 0, k = {};
				for (let e of u.rows) k[e.key] = {
					perDay: e.perDay,
					wholeBatchPerDay: e.wholeBatchPerDay,
					basePerDay: e.basePerDay * y,
					worldPerDay: e.worldPerDay * y,
					technologyPerDay: e.technologyPerDay * y
				};
				let x = {
					...u.facility.profile.conditions,
					2036: `${t}01`,
					2024: m.sources[0]?.element || "1"
				}, N = [...b, ...S], A = c(n, s, u.facility.profile, x, N), O = {
					eligible: !0,
					empty: !1,
					activeWorking: I > 0,
					kind: "collection",
					laborId: i,
					score: s,
					scoreSource: o,
					talent: q ? {
						id: q.id,
						name: q.name,
						level: q.level,
						description: q.description
					} : null,
					talentSource: w,
					multiplier: g,
					comparableMultiplier: I > 0 ? g : 0,
					finalSeconds: null,
					baseSeconds: null,
					secondsSaved: null,
					probability: null,
					primaryMaterialKey: m.key,
					primaryPerDay: m.perDay,
					primaryWholeBatchPerDay: m.wholeBatchPerDay,
					materials: k,
					rows: u.rows,
					activeEntries: (A?.active || []).map((e) => ({
						id: e.id,
						name: e.name,
						sourceKind: e.sourceKind || "talent"
					})),
					ignoredEntries: u.ignored || [],
					lockedTechs: u.locked || [],
					otherEffects: A ? r(u.facility.profile, A.effects || []) : []
				};
				(!M || O.primaryPerDay > M.primaryPerDay) && (M = O);
				continue;
			}
			if ("hatching" === e.profileId) {
				let t = u(n, s, {
					...g.conditions,
					2023: String(e.element || "1")
				}, [
					...b,
					...S,
					...x
				], !0);
				if (!t) continue;
				let l = t.baseSeconds / t.finalSeconds, a = {
					eligible: !0,
					empty: !1,
					activeWorking: !0,
					kind: "hatching",
					laborId: i,
					score: s,
					scoreSource: o,
					talent: q ? {
						id: q.id,
						name: q.name,
						level: q.level,
						description: q.description
					} : null,
					talentSource: w,
					multiplier: l,
					comparableMultiplier: l,
					finalSeconds: t.finalSeconds,
					baseSeconds: t.baseSeconds,
					secondsSaved: t.secondsSaved,
					probability: null,
					primaryMaterialKey: null,
					primaryPerDay: null,
					primaryWholeBatchPerDay: null,
					materials: {},
					rows: [],
					activeEntries: t.active.map((e) => ({
						id: e.id,
						name: e.name,
						sourceKind: e.sourceKind || "talent"
					})),
					ignoredEntries: t.ignored.map((e) => ({
						id: e.id,
						name: e.name
					})),
					lockedTechs: k.map((e) => ({
						id: e.id,
						name: e.name,
						requiredPlayerLevel: e.requiredPlayerLevel
					})),
					otherEffects: r(g, t.effects || [])
				};
				(!M || a.finalSeconds < M.finalSeconds) && (M = a);
				continue;
			}
			let A = {
				...g.conditions,
				2023: String(e.element || "1"),
				2024: String(e.element || "1"),
				1021: String(e.seedType || "1")
			}, O = [
				...b,
				...S,
				...x
			], B = Number.isFinite(e.baseSeconds) && e.baseSeconds > 0 ? e.baseSeconds : null, G = c(n, s, g, A, O, B);
			if (G && !G.unsupported) if ("probability" === g.mode) {
				let e = {
					eligible: !0,
					empty: !1,
					activeWorking: !0,
					kind: "probability",
					laborId: i,
					score: s,
					scoreSource: o,
					talent: q ? {
						id: q.id,
						name: q.name,
						level: q.level,
						description: q.description
					} : null,
					talentSource: w,
					multiplier: null,
					comparableMultiplier: 0,
					finalSeconds: null,
					baseSeconds: null,
					secondsSaved: null,
					probability: G.combined,
					primaryMaterialKey: null,
					primaryPerDay: null,
					primaryWholeBatchPerDay: null,
					materials: {},
					rows: [],
					activeEntries: G.active.map((e) => ({
						id: e.id,
						name: e.name,
						sourceKind: e.sourceKind || "talent"
					})),
					ignoredEntries: G.ignored.map((e) => ({
						id: e.id,
						name: e.name
					})),
					lockedTechs: k.map((e) => ({
						id: e.id,
						name: e.name,
						requiredPlayerLevel: e.requiredPlayerLevel
					})),
					otherEffects: r(g, G.effects || [])
				};
				(!M || e.probability > M.probability) && (M = e);
			} else {
				if (null === G.efficiency) continue;
				let e = 1 + G.efficiency, t = {
					eligible: !0,
					empty: !1,
					activeWorking: !0,
					kind: "production",
					laborId: i,
					score: s,
					scoreSource: o,
					talent: q ? {
						id: q.id,
						name: q.name,
						level: q.level,
						description: q.description
					} : null,
					talentSource: w,
					multiplier: e,
					comparableMultiplier: e,
					finalSeconds: G.effectiveSeconds,
					baseSeconds: B,
					secondsSaved: null !== G.effectiveSeconds && null !== B ? B - G.effectiveSeconds : null,
					nominalRatio: G.nominalRatio,
					beforeRoundingSeconds: G.beforeRoundingSeconds,
					probability: null,
					primaryMaterialKey: null,
					primaryPerDay: null,
					primaryWholeBatchPerDay: null,
					materials: {},
					rows: [],
					activeEntries: G.active.map((e) => ({
						id: e.id,
						name: e.name,
						sourceKind: e.sourceKind || "talent"
					})),
					ignoredEntries: G.ignored.map((e) => ({
						id: e.id,
						name: e.name
					})),
					lockedTechs: k.map((e) => ({
						id: e.id,
						name: e.name,
						requiredPlayerLevel: e.requiredPlayerLevel
					})),
					otherEffects: r(g, G.effects || [])
				};
				(!M || t.multiplier > M.multiplier) && (M = t);
			}
		}
		return M || (N.length ? {
			eligible: !1,
			reason: "missing-score",
			missingLaborIds: N
		} : {
			eligible: !1,
			reason: "unsupported"
		});
	}
	function ei({ ev: e, slot: t, sIdx: i, goal: n, probSlotPositions: l }) {
		let r, a = l.size, s = l.get(i), o = Array(a).fill(0n);
		void 0 !== s && null !== e.probability && (o[s] = -Q(e.probability));
		let d = e.activeWorking ? -1n : 0n, u = -Q(e.comparableMultiplier || 0);
		if ("priority-material" === n.type) r = [
			-Q(e.materials?.[n.materialKey]?.perDay || 0),
			d,
			u,
			...o
		];
		else if ("priority-slot" === n.type) {
			let i = 0n, l = 0n;
			t.slotInstanceId === n.slotInstanceId && (i = e.activeWorking ? -1n : 0n, e.activeWorking && (l = "hatching" === e.kind ? null != e.finalSeconds ? Q(e.finalSeconds) : 999999999000n : "probability" === e.kind ? -Q(e.probability || 0) : "collection" === e.kind ? -Q(e.primaryPerDay || 0) : null != e.finalSeconds ? Q(e.finalSeconds) : -Q(e.comparableMultiplier || 0))), r = [
				i,
				l,
				d,
				u,
				...o
			];
		} else r = [
			d,
			u,
			...o
		];
		return r;
	}
	function en({ isKeptCurrent: e, petRank: t, totalPets: i, totalSlots: n, ...l }) {
		let r = ei(l), { sIdx: a } = l, s = BigInt(i + 3);
		return {
			full: [
				...r,
				e ? -1n : 0n,
				BigInt(t + 1) * s ** BigInt(Math.max(0, n - 1 - a))
			],
			businessLen: r.length
		};
	}
	function el({ activeSlots: e, pets: t, evalMatrix: i, emptyEvals: n, goal: l, probSlotPositions: r, lockedSlotToPetIdx: a = new Map(), forbiddenPets: s = new Set(), enablePruning: o = !0 }) {
		let d = e.length, u = t.length;
		if (0 === d) return {
			assignedPetBySlotIdx: [],
			totalCost: X(2),
			businessLen: 0,
			edgeCount: 0
		};
		let c = new Set();
		for (let [, e] of a) e >= 0 && c.add(e);
		let f = Array.from({ length: d }, () => []), p = Array(d), m = 0, y = 0, h = new Set();
		for (let o = 0; o < d; o++) {
			let b = e[o], g = en({
				ev: n[o],
				slot: b,
				sIdx: o,
				goal: l,
				probSlotPositions: r,
				isKeptCurrent: "confirmed-empty" === b.currentStatus,
				petRank: u,
				totalPets: u,
				totalSlots: d
			});
			if (p[o] = g.full, m = g.businessLen, y = g.full.length, a.has(o)) {
				let e = a.get(o);
				if (e >= 0) {
					let n = i[o][e];
					if (!n || !n.eligible) return null;
					let a = en({
						ev: n,
						slot: b,
						sIdx: o,
						goal: l,
						probSlotPositions: r,
						isKeptCurrent: "confirmed" === b.currentStatus && b.currentPetGuid === t[e].guid,
						petRank: e,
						totalPets: u,
						totalSlots: d
					});
					f[o].push({
						petIdx: e,
						cost: a.full,
						businessLen: a.businessLen
					}), p[o] = Array(y).fill(10n ** 30n), h.add(e);
				}
				continue;
			}
			for (let e = 0; e < u; e++) {
				if (c.has(e) || s.has(e)) continue;
				let n = i[o][e];
				if (!n || !n.eligible) continue;
				let a = "confirmed" === b.currentStatus && b.currentPetGuid === t[e].guid;
				a && h.add(e);
				let p = en({
					ev: n,
					slot: b,
					sIdx: o,
					goal: l,
					probSlotPositions: r,
					isKeptCurrent: a,
					petRank: e,
					totalPets: u,
					totalSlots: d
				});
				f[o].push({
					petIdx: e,
					cost: p.full,
					businessLen: p.businessLen
				});
			}
		}
		let b = null, g = f, I = u;
		if (o && u > d + 4) {
			let e = new Map((b = [...function(e, t, i) {
				let n = new Set(i);
				for (let i = 0; i < t; i++) {
					let l = e[i];
					if (l.length <= t + 2) {
						for (let e of l) n.add(e.petIdx);
						continue;
					}
					let r = [...l].sort((e, t) => ee(e.cost, t.cost)), a = r[t]?.cost;
					for (let e = 0; e < r.length; e++) if (e <= t || a && 0 >= ee(r[e].cost, a, r[e].businessLen)) n.add(r[e].petIdx);
					else break;
				}
				return n;
			}(f, d, h)].sort((e, t) => e - t)).map((e, t) => [e, t]));
			I = b.length, g = f.map((t) => t.filter((t) => e.has(t.petIdx)).map((t) => ({
				petIdx: e.get(t.petIdx),
				cost: t.cost
			})));
		}
		let S = 0;
		for (let e of g) S += e.length;
		let { assignedPetIdx: k, totalCost: x } = function(e, t, i, n, l) {
			if (0 === e) return {
				assignedPetIdx: [],
				totalCost: X(l)
			};
			let r = 1 + e, a = r + t, s = a + e, o = s + 1, d = Array.from({ length: o }, () => []), u = (e, t, i, n) => {
				let l = {
					to: t,
					rev: d[t].length,
					cap: i,
					cost: n
				}, r = {
					to: e,
					rev: d[e].length,
					cap: 0,
					cost: function(e) {
						let t = Array(e.length);
						for (let i = 0; i < e.length; i++) t[i] = -e[i];
						return t;
					}(n)
				};
				return d[e].push(l), d[t].push(r), l;
			}, c = X(l), f = Array.from({ length: e }, () => []);
			for (let t = 0; t < e; t++) {
				for (let e of (u(0, 1 + t, 1, c), i[t])) {
					let i = u(1 + t, r + e.petIdx, 1, e.cost);
					f[t].push({
						petIdx: e.petIdx,
						edge: i
					});
				}
				u(1 + t, a + t, 1, n[t]), u(a + t, s, 1, c);
			}
			for (let e = 0; e < t; e++) u(r + e, s, 1, c);
			let p = X(l);
			for (let t = 0; t < e; t++) {
				let e = Array(o).fill(null), t = new Uint8Array(o), i = new Int32Array(o).fill(-1), n = new Int32Array(o).fill(-1);
				e[0] = X(l);
				let r = [0], a = 0;
				for (t[0] = 1; a < r.length;) {
					let l = r[a++];
					t[l] = 0;
					let s = e[l], o = d[l];
					for (let a = 0; a < o.length; a++) {
						let d = o[a];
						if (d.cap <= 0) continue;
						let u = Z(s, d.cost), c = e[d.to];
						(null === c || 0 > ee(u, c)) && (e[d.to] = u, i[d.to] = l, n[d.to] = a, t[d.to] || (r.push(d.to), t[d.to] = 1));
					}
				}
				if (null === e[s]) throw Error("Exact bipartite flow failed to augment all slots");
				p = Z(p, e[s]);
				let u = s;
				for (; 0 !== u;) {
					let e = i[u], t = n[u], l = d[e][t];
					l.cap -= 1, d[u][l.rev].cap += 1, u = e;
				}
			}
			let m = Array(e).fill(-1);
			for (let t = 0; t < e; t++) for (let e of f[t]) if (0 === e.edge.cap) {
				m[t] = e.petIdx;
				break;
			}
			return {
				assignedPetIdx: m,
				totalCost: p
			};
		}(d, I, g, p, y);
		return {
			assignedPetBySlotIdx: k.map((e) => e < 0 ? -1 : b ? b[e] : e),
			totalCost: x,
			businessLen: m,
			edgeCount: S
		};
	}
	const compute = function({ slots: e, individuals: t, assignmentIndex: i, productionData: n, homeCollectionData: l, unlockedTechIds: r = [], unlockedWorldBuffIds: a = [], observedPlayerLevel: s = null, manualPlayerLevel: o = null, manualScoreOverrides: d = {}, manualTalentOverrides: u = {}, goal: c = { type: "balanced" }, lockedSlotIds: f = [], includeOutsideOccupied: p = !1, selectedBuildingGuids: m = [], externalOccupancies: h = {}, clearedOutsidePetGuids: b = [], confirmedInsidePetGuids: g = [], outsideMissingBackpackOccupants: I = [], costs: S = null, computeEquivalents: k = !0 }, x = () => {}) {
		let v, P = "u" > typeof performance ? performance.now() : Date.now(), w = function(e, t, i = null) {
			let n = (e) => Number.isInteger(e) && e > 0;
			if (n(e)) return e;
			let l = t ?? i;
			return n(l) ? l : null;
		}(o, s), M = new Set((n.scores || []).map((e) => Number(e.id))), N = new Map((n.talents || []).map((e) => [String(e.id), e])), q = new Map((n.profiles || []).map((e) => [e.id, e])), A = new Set(f), O = new Set(b || []), B = new Set(g || []), G = [...e].map((e) => ({ ...e })).sort((e, t) => e.slotInstanceId.localeCompare(t.slotInstanceId)), C = [...t].sort((e, t) => {
			var i, n;
			return (i = e.guid) === (n = t.guid) ? 0 : i.length !== n.length ? i.length - n.length : i < n ? -1 : 1;
		}), j = new Map(C.map((e, t) => [e.guid, t])), $ = new Set(m.length > 0 ? m : G.map((e) => e.buildingGuid).filter(Boolean)), D = c?.type === "coin-joint" ? S?.daily?.ranch?.recommendation : null;
		D?.buildingGuid && $.add(D.buildingGuid);
		for (let e = 0; e < G.length; e++) {
			let t = G[e];
			"confirmed" === t.currentStatus && t.currentPetGuid && !j.has(t.currentPetGuid) && (G[e] = {
				...t,
				currentStatus: "unconfirmed",
				currentPetGuid: null,
				referencedPetGuid: t.referencedPetGuid || t.currentPetGuid,
				missingFromBackpack: !0,
				conflictNote: `建筑记录的在岗个体（GUID ${t.currentPetGuid}）未在当前背包中找到，无法参与重排，当前基线与补抓比较待补`
			});
		}
		let R = new Set(), K = new Map();
		for (let e = 0; e < G.length; e++) {
			let t = G[e];
			"confirmed" === t.currentStatus && t.currentPetGuid && (K.has(t.currentPetGuid) || K.set(t.currentPetGuid, []), K.get(t.currentPetGuid).push(e));
		}
		for (let [e, t] of K.entries()) {
			if (t.length < 2) continue;
			let i = j.has(e) ? C[j.get(e)] : null, n = i?.workBuildGuid ? t.filter((e) => G[e].buildingGuid === i.workBuildGuid) : [], l = 1 === n.length ? n[0] : -1;
			for (let n of t) n !== l && (R.add(n), G[n] = {
				...G[n],
				currentStatus: "unconfirmed",
				currentPetGuid: null,
				conflictNote: l >= 0 ? `个体 ${i?.displayName || e} 在多个岗位重复出现，已仅保留与 work_build 一致的岗位` : `个体 ${i?.displayName || e} 在多个岗位重复出现且缺少唯一 work_build 佐证，当前派驻待核`
			});
		}
		let E = new Set();
		for (let e of G) if ("confirmed" === e.currentStatus && e.currentPetGuid) {
			let t = j.get(e.currentPetGuid), i = void 0 !== t ? C[t] : null;
			i && i.workBuildGuid && i.workBuildGuid === e.buildingGuid && E.add(i.guid);
		}
		let F = new Set(), L = new Set(), W = new Map();
		if ($.size > 0 || D) for (let e = 0; e < C.length; e++) {
			let t = C[e], i = null, n = h && Object.hasOwn(h, t.guid) ? h[t.guid] : null, l = O.has(t.guid), r = B.has(t.guid) || E.has(t.guid);
			if (n && n.buildingGuid && !$.has(n.buildingGuid) && !("building-conflict" === n.source && r)) i = {
				buildingGuid: n.buildingGuid,
				buildingName: n.buildingName || t.occupiedBuildingName || null,
				source: n.source || "building-record"
			};
			else if (!l && !r) {
				if (t.workBuildGuid && !$.has(t.workBuildGuid)) i = {
					buildingGuid: t.workBuildGuid,
					buildingName: t.occupiedBuildingName || null,
					source: t.occupiedBuildingSource || "work-build"
				};
				else if (t.occupiedBuildingGuid && !$.has(t.occupiedBuildingGuid)) i = {
					buildingGuid: t.occupiedBuildingGuid,
					buildingName: t.occupiedBuildingName || null,
					source: t.occupiedBuildingSource || "building-record"
				};
				else if (Array.isArray(t.buildingRecordGuids) && t.buildingRecordGuids.length > 0) {
					let e = t.buildingRecordGuids.filter((e) => !$.has(e));
					e.length > 0 && (i = {
						buildingGuid: e[0],
						buildingName: t.occupiedBuildingName || null,
						source: "building-conflict"
					});
				}
			}
			i && (W.set(t.guid, i), p || (F.add(e), L.add(t.guid)));
		}
		for (let e = 0; e < G.length; e++) {
			let t = G[e];
			if ("confirmed" === t.currentStatus && t.currentPetGuid) {
				let i = W.get(t.currentPetGuid);
				i && i.buildingGuid !== t.buildingGuid && (R.add(e), G[e] = {
					...t,
					currentStatus: "unconfirmed",
					currentPetGuid: null,
					conflictNote: `个体在范围外建筑（${i.buildingName || i.buildingGuid}）已有在岗记录，与本岗位冲突，当前派驻待核`
				});
			}
		}
		x({ stage: "evaluating" });
		let z = G.length, T = C.length, U = Array(z), H = Array.from({ length: z }, () => Array(T)), _ = new Map(), V = 0;
		for (let e = 0; e < z; e++) {
			let t = G[e], s = q.get(t.profileId);
			s?.mode === "probability" && _.set(e, V++), U[e] = et({
				slot: t,
				individual: null,
				assignmentIndex: i,
				productionData: n,
				homeCollectionData: l,
				unlockedTechIds: r,
				unlockedWorldBuffIds: a,
				playerLevel: w,
				manualScoreOverrides: d,
				manualTalentOverrides: u,
				validScores: M,
				talentsById: N,
				profilesById: q
			});
			for (let s = 0; s < T; s++) H[e][s] = et({
				slot: t,
				individual: C[s],
				assignmentIndex: i,
				productionData: n,
				homeCollectionData: l,
				unlockedTechIds: r,
				unlockedWorldBuffIds: a,
				playerLevel: w,
				manualScoreOverrides: d,
				manualTalentOverrides: u,
				validScores: M,
				talentsById: N,
				profilesById: q
			});
		}
		let Y = new Map(), Q = new Set(), Z = [];
		for (let e = 0; e < z; e++) {
			let t = G[e];
			if (A.has(t.slotInstanceId)) if ("confirmed" === t.currentStatus && t.currentPetGuid) {
				if (!j.has(t.currentPetGuid)) {
					Z.push({
						slotInstanceId: t.slotInstanceId,
						buildingName: t.buildingName,
						slotLabel: t.label,
						guid: t.currentPetGuid,
						reason: "锁定奇波不在当前背包中，未落实锁定"
					});
					continue;
				}
				let i = j.get(t.currentPetGuid), n = H[e][i];
				Q.has(i) ? Z.push({
					slotInstanceId: t.slotInstanceId,
					buildingName: t.buildingName,
					slotLabel: t.label,
					guid: t.currentPetGuid,
					reason: "同一奇波被锁定在多个岗位，未落实重复锁定"
				}) : n?.eligible ? (Y.set(e, i), Q.add(i), F.delete(i)) : Z.push({
					slotInstanceId: t.slotInstanceId,
					buildingName: t.buildingName,
					slotLabel: t.label,
					guid: t.currentPetGuid,
					reason: n?.reason === "missing-score" ? "锁定奇波缺少本工种评分，请先补充评分后才能落实锁定" : "锁定奇波不满足本岗位工种或体型条件，未落实锁定"
				});
			} else "confirmed-empty" === t.currentStatus ? Y.set(e, -1) : Z.push({
				slotInstanceId: t.slotInstanceId,
				buildingName: t.buildingName,
				slotLabel: t.label,
				guid: t.referencedPetGuid || t.currentPetGuid || null,
				reason: t.missingFromBackpack ? `建筑记录的在岗个体（GUID ${t.referencedPetGuid || "未知"}）未在导入背包中找到，无法落实锁定` : R.has(e) ? "同一奇波在多个岗位重复出现，当前派驻待核，无法落实锁定" : "当前派驻待确认，请先在待补项确认现任后再锁定"
			});
		}
		x({ stage: "solving" });
		let er = c?.type === "coin-joint" && !!S?.jointCatalog, ea = null;
		v = er ? {
			assignedPetBySlotIdx: (ea = J({
				slots: G,
				individuals: C,
				assignmentIndex: i,
				productionData: n,
				homeCollectionData: l,
				jointCatalog: S.jointCatalog,
				basePrices: S.basePrices || {},
				unlockedTechIds: r,
				observedTechLevels: S.observedTechLevels || {},
				unlockedWorldBuffIds: a,
				playerLevel: w,
				manualScoreOverrides: d,
				manualTalentOverrides: u,
				lockedSlotIds: f,
				forbiddenPets: F,
				outsideOccupancyByPetGuid: W,
				includeOutsideOccupied: p,
				jointConfig: S,
				exactMaxAssignments: S.exactMaxAssignments ?? 1e3,
				reportProgress: x
			})).bestAssign,
			totalCost: [],
			businessLen: 0,
			edgeCount: ea.evaluatedAssignments
		} : el({
			activeSlots: G,
			pets: C,
			evalMatrix: H,
			emptyEvals: U,
			goal: c,
			probSlotPositions: _,
			lockedSlotToPetIdx: Y,
			forbiddenPets: F,
			enablePruning: !0
		});
		let es = "u" > typeof performance ? performance.now() : Date.now(), eo = Array.from({ length: z }, () => []);
		if (!er && k && z > 0 && T > 1) {
			x({ stage: "alternatives" });
			let e = C.map((e, t) => G.map((e, i) => {
				let n = H[i][t];
				return !Y.has(i) && n?.eligible ? ei({
					ev: n,
					slot: e,
					sIdx: i,
					goal: c,
					probSlotPositions: _
				}).join(",") : "";
			}).join("|"));
			for (let t = 0; t < z; t++) {
				if (Y.has(t)) continue;
				let i = v.assignedPetBySlotIdx[t], n = new Map();
				i >= 0 && n.set(e[i], !0);
				for (let l = 0; l < T; l++) {
					if (l === i || F.has(l) || Q.has(l) || !H[t][l]?.eligible) continue;
					let r = e[l];
					if (!n.has(r)) {
						let e = new Map(Y);
						e.set(t, l);
						let i = el({
							activeSlots: G,
							pets: C,
							evalMatrix: H,
							emptyEvals: U,
							goal: c,
							probSlotPositions: _,
							lockedSlotToPetIdx: e,
							forbiddenPets: F,
							enablePruning: !0
						});
						n.set(r, i && 0 === ee(i.totalCost, v.totalCost, v.businessLen));
					}
					n.get(r) && eo[t].push({
						guid: C[l].guid,
						displayName: C[l].displayName,
						speciesId: C[l].speciesId,
						score: H[t][l].score
					});
				}
			}
		}
		let ed = new Map();
		for (let e = 0; e < z; e++) {
			let t = v.assignedPetBySlotIdx[e];
			t >= 0 && ed.set(C[t].guid, G[e]);
		}
		let eu = [], ec = 0, ef = 0, ep = 0, em = 0, ey = 0, eh = !0, eb = new Map(), eg = new Map(), eI = new Map(), eS = new Map(), ek = new Map();
		for (let e = 0; e < z; e++) {
			let t = G[e], i = v.assignedPetBySlotIdx[e], n = i >= 0 ? C[i] : null, l = i >= 0 ? H[e][i] : U[e];
			n && ec++, l.activeWorking && ef++, ey += l.comparableMultiplier || 0;
			let r = null, a = null;
			if ("confirmed" === t.currentStatus && t.currentPetGuid && j.has(t.currentPetGuid)) {
				let i = j.get(t.currentPetGuid);
				r = C[i], a = H[e][i];
			} else "confirmed-empty" === t.currentStatus && (a = U[e]);
			let s = "confirmed" === t.currentStatus && a?.eligible || "confirmed-empty" === t.currentStatus;
			s ? em += a.comparableMultiplier || 0 : eh = !1;
			let o = "confirmed" === t.currentStatus ? t.currentPetGuid : null, d = n ? n.guid : null, u = ("confirmed" === t.currentStatus || "confirmed-empty" === t.currentStatus) && o !== d;
			for (let [e, t] of (u && ep++, Object.entries(l.materials || {}))) eg.set(e, (eg.get(e) || 0) + (t.perDay || 0)), eS.set(e, (eS.get(e) || 0) + (t.wholeBatchPerDay || 0)), ek.has(e) || ek.set(e, !0), s || ek.set(e, !1);
			if (s) for (let [e, t] of Object.entries(a.materials || {})) eb.set(e, (eb.get(e) || 0) + (t.perDay || 0)), eI.set(e, (eI.get(e) || 0) + (t.wholeBatchPerDay || 0)), ek.has(e) || ek.set(e, !0);
			let c = [];
			if (n) {
				let t = j.get(n.guid);
				for (let i = 0; i < z; i++) i !== e && H[i][t]?.eligible && c.push({
					slotInstanceId: G[i].slotInstanceId,
					buildingName: G[i].buildingName,
					slotLabel: G[i].label,
					score: H[i][t].score
				});
			}
			let f = function(e, t, i, n) {
				if ("unconfirmed" === n) return {
					comparable: !1,
					kind: i.kind,
					label: "collection" === i.kind && null !== i.primaryPerDay ? `预计 ${i.primaryPerDay.toFixed(2)}/日 \xb7 当前派驻待补` : "hatching" === i.kind && null !== i.finalSeconds ? `预计 ${i.finalSeconds} 秒 \xb7 当前派驻待补` : "probability" === i.kind && null !== i.probability ? `预计 ${(100 * i.probability).toFixed(2)}% \xb7 当前派驻待补` : null !== i.multiplier ? `预计 ${i.multiplier.toFixed(2)}\xd7 \xb7 当前派驻待补` : "当前派驻待补",
					deltaValue: null,
					deltaPercent: null
				};
				if ("confirmed-empty" === n && !i.empty && e.needsWorker) return {
					comparable: !0,
					newlyStaffed: !0,
					kind: i.kind,
					deltaValue: "collection" === i.kind ? i.primaryPerDay : "probability" === i.kind ? i.probability : i.multiplier,
					deltaPercent: null,
					label: "collection" === i.kind && null !== i.primaryPerDay ? `新开工，每日约 ${i.primaryPerDay.toFixed(2)}` : "probability" === i.kind && null !== i.probability ? `新开工，${(100 * i.probability).toFixed(2)}%` : null !== i.multiplier ? `新开工，倍率 ${i.multiplier.toFixed(2)}\xd7` : "新开工"
				};
				if (!t || !t.eligible) return {
					comparable: !1,
					kind: i.kind,
					label: "当前派驻数据不全，暂不计增幅",
					deltaValue: null,
					deltaPercent: null
				};
				if ("collection" === i.kind) {
					let e = t.primaryPerDay ?? 0, n = i.primaryPerDay ?? 0, l = n - e, r = e > 0 ? l / e * 100 : null;
					return {
						comparable: !0,
						kind: "collection",
						before: e,
						after: n,
						deltaValue: l,
						deltaWholeBatch: (i.primaryWholeBatchPerDay ?? 0) - (t.primaryWholeBatchPerDay ?? 0),
						deltaPercent: r,
						label: 1e-6 > Math.abs(l) ? "不变" : l > 0 ? `多 ${l.toFixed(2)}/日${null !== r ? `（+${r.toFixed(2)}%）` : ""}` : `少 ${Math.abs(l).toFixed(2)}/日${null !== r ? `（−${Math.abs(r).toFixed(2)}%）` : ""}`
					};
				}
				if ("hatching" === i.kind) {
					let e = t.finalSeconds ?? 0, n = i.finalSeconds ?? 0, l = e - n;
					return {
						comparable: !0,
						kind: "hatching",
						before: e,
						after: n,
						deltaValue: l,
						deltaPercent: e > 0 ? l / e * 100 : null,
						label: 0 === l ? "不变" : l > 0 ? `每次省 ${l} 秒` : `每次慢 ${Math.abs(l)} 秒`
					};
				}
				if ("probability" === i.kind) {
					let e = t.probability ?? 0, n = i.probability ?? 0, l = (n - e) * 100;
					return {
						comparable: !0,
						kind: "probability",
						before: e,
						after: n,
						deltaValue: n - e,
						deltaPercent: null,
						label: 1e-4 > Math.abs(l) ? "不变" : l > 0 ? `增加 ${l.toFixed(2)} 个百分点` : `减少 ${Math.abs(l).toFixed(2)} 个百分点`
					};
				}
				let l = t.multiplier ?? 0, r = i.multiplier ?? 0, a = r - l, s = l > 0 ? a / l * 100 : null, o = null != t.finalSeconds && null != i.finalSeconds ? t.finalSeconds - i.finalSeconds : null;
				return {
					comparable: !0,
					kind: "production",
					before: l,
					after: r,
					deltaValue: a,
					deltaPercent: s,
					secondsSaved: o,
					label: null !== o && 0 !== o ? o > 0 ? `每次省 ${o} 秒` : `每次慢 ${Math.abs(o)} 秒` : 1e-6 > Math.abs(a) ? "不变" : a > 0 ? `效率 +${(100 * a).toFixed(2)} 个百分点${null !== s ? `（+${s.toFixed(2)}%）` : ""}` : `效率 −${(100 * Math.abs(a)).toFixed(2)} 个百分点${null !== s ? `（−${Math.abs(s).toFixed(2)}%）` : ""}`
				};
			}(t, a, l, t.currentStatus);
			eu.push({
				slot: t,
				locked: Y.has(e),
				current: {
					status: t.currentStatus,
					pet: r,
					eval: a
				},
				recommended: {
					pet: n,
					eval: l,
					changedFromCurrent: u,
					delta: f,
					equivalentAlternatives: eo[e],
					otherSlotDemands: c
				}
			});
		}
		let ex = [...new Set([...eb.keys(), ...eg.keys()])].sort().map((e) => {
			let t = !0 === ek.get(e), n = t ? eb.get(e) || 0 : null, l = eg.get(e) || 0, r = t ? l - n : null, a = i.resourceNames?.[e];
			return {
				key: e,
				name: a?.name || e,
				before: n,
				after: l,
				wholeBatchBefore: t ? eI.get(e) || 0 : null,
				wholeBatchAfter: eS.get(e) || 0,
				diff: r,
				pct: t && n > 0 ? r / n * 100 : null,
				comparable: t
			};
		}), ev = new Set(Object.values(ea?.allocation?.dailyPlan?.ranch?.members ?? {}).flatMap((e) => e.map((e) => e.guid))), eP = ea?.allocation?.dailyPlan?.ranch?.caretakerAssignment?.recommended?.guid, ew = C.map((e, t) => {
			let i = ed.get(e.guid) || null, n = [], l = [];
			for (let e = 0; e < z; e++) {
				let r = H[e][t];
				r?.eligible ? n.push({
					slotInstanceId: G[e].slotInstanceId,
					buildingName: G[e].buildingName,
					slotLabel: G[e].label,
					kind: r.kind,
					laborId: r.laborId,
					score: r.score,
					multiplier: r.multiplier,
					primaryMaterialKey: r.primaryMaterialKey,
					primaryPerDay: r.primaryPerDay,
					primaryWholeBatchPerDay: r.primaryWholeBatchPerDay,
					finalSeconds: r.finalSeconds,
					probability: r.probability,
					isAssignedHere: i?.slotInstanceId === G[e].slotInstanceId
				}) : r?.reason === "missing-score" && l.push({
					slotInstanceId: G[e].slotInstanceId,
					buildingName: G[e].buildingName,
					missingLaborIds: r.missingLaborIds
				});
			}
			let r = null, a = W.get(e.guid) || null;
			if (!i) if (eP === e.guid) r = "建议去向：奇波牧场 · 照料";
			else if (ev.has(e.guid)) r = "建议去向：奇波牧场 · 放牧";
			else if (L.has(e.guid)) {
				let e = a?.source === "building-record" ? "来自建筑派驻记录" : a?.source === "manual-override" ? "来自手动现任确认" : a?.source === "building-conflict" ? "多栋范围外建筑存在派驻记录" : a?.source === "both" ? "work_build 与建筑记录一致" : "来自 work_build", t = a?.buildingName ? `${a.buildingName}，` : "";
				r = `占用于当前排班范围外的建筑（${t}${e}，可手动释放）`;
			} else r = 0 === n.length && l.length > 0 ? "相关工种评分待补" : 0 === n.length ? "不适配当前选定建筑的工种或体型" : "当前选定岗位已有更优或同效保留个体";
			return {
				pet: e,
				assignedSlot: i ? {
					slotInstanceId: i.slotInstanceId,
					buildingName: i.buildingName,
					slotLabel: i.label
				} : null,
				outsideOccupied: L.has(e.guid),
				outsideBuildingGuid: a?.buildingGuid ?? null,
				outsideBuildingName: a?.buildingName ?? null,
				outsideOccupancySource: a?.source ?? null,
				eligibleSlots: n,
				missingForSelectedSlots: l,
				unassignedReason: r
			};
		});
		function* eM(e = 1) {
			if (0 === z) return eE;
			let t = (t) => ({
				...t,
				...y(t, e)
			});
			if (!y({
				min: 0,
				max: 0
			}, e)) throw RangeError("该最高已解锁世界等级的工种评分范围待核");
			let s = performance.now(), o = 0;
			if (er && ea) {
				let c = Object.values(i.species), m = c.filter((e) => e.capturable).sort((e, t) => Number(e.iconographyNumber || 999999) - Number(t.iconographyNumber || 999999) || e.id.localeCompare(t.id)), y = c.length - m.length, h = [];
				for (let e = 0; e < z; e++) Y.has(e) || h.push(e);
				let b = new Set();
				for (let e = 0; e < z; e++) if (ea.bestAssign[e] >= 0 && b.add(ea.bestAssign[e]), "confirmed" === G[e].currentStatus && G[e].currentPetGuid) {
					let t = j.get(G[e].currentPetGuid);
					void 0 !== t && b.add(t);
				}
				for (let e = 0; e < z; e++) {
					if (Y.has(e)) continue;
					let t = [];
					for (let i = 0; i < T; i++) !F.has(i) && H[e][i]?.eligible && t.push({
						p: i,
						sc: H[e][i].score || 0
					});
					for (let e of (t.sort((e, t) => t.sc - e.sc || e.p - t.p), t.slice(0, 3))) b.add(e.p);
				}
				let g = [...b].sort((e, t) => e - t), I = g.map((e) => C[e]), k = C.filter((e, t) => !F.has(t) && !b.has(t)), x = new Map(g.map((e, t) => [e, t])), v = new Set();
				for (let e of F) x.has(e) && v.add(x.get(e));
				let P = ea.bestAssign.map((e) => e >= 0 ? x.get(e) ?? -1 : -1), M = !!ea.feasible, N = !M && "search-exhausted" === ea.infeasibilityStatus, q = M ? ea.netCoins - (ea.allocation?.dailyPlan?.cookingRefinement?.gain ?? 0) : null, A = [], O = 0, B = 0, $ = !1, D = new Map(), R = new Map(), K = (e, s) => {
					let o = {};
					for (let i of e.labor.map(t)) o[i.id] = "low" === s ? i.min : i.max;
					let c = h.map((t) => {
						let i = G[t];
						if (i.petSizes?.length && !i.petSizes.includes(e.sizeType)) return "";
						let n = i.laborIds.map((e) => Object.hasOwn(o, e) ? o[e] : "-").join(",");
						return i.profileId.startsWith("collection-") ? `${e.id}:${n}` : n;
					}).join("|");
					if (D.has(c)) return D.get(c);
					let m = [...I, {
						guid: `999999999999999999999${e.id}`,
						speciesId: e.id,
						speciesTitle: e.title,
						displayName: `${e.title}（新捕捉）`,
						ordinal: "",
						level: null,
						image: e.image,
						sizeType: e.sizeType,
						speciesLabor: e.labor,
						scores: o,
						laborObserved: !0,
						missingLaborIds: [],
						talentObserved: !0,
						talentsByLabor: {},
						workBuildGuid: null,
						releaseLocked: !1,
						source: "capture-candidate"
					}], y = J({
						slots: G,
						individuals: m,
						assignmentIndex: i,
						productionData: n,
						homeCollectionData: l,
						jointCatalog: S.jointCatalog,
						basePrices: S.basePrices || {},
						unlockedTechIds: r,
						observedTechLevels: S.observedTechLevels || {},
						unlockedWorldBuffIds: a,
						playerLevel: w,
						manualScoreOverrides: d,
						manualTalentOverrides: u,
						lockedSlotIds: f,
						forbiddenPets: v,
						outsideOccupancyByPetGuid: W,
						includeOutsideOccupied: p,
						jointConfig: S,
						seedAssignments: [P],
						exactMaxAssignments: Math.min(32, S.exactMaxAssignments ?? 1e3),
						augmentOnlyPetIdx: I.length,
						extraIdleFeedPets: k,
						sharedAllocMemo: R
					}), b = I.length;
					y.feasible || "search-exhausted" !== y.infeasibilityStatus || ($ = !0);
					let g = !M && !N && !!y.feasible, x = M && y.feasible && null !== q ? Number((y.netCoins - q).toFixed(4)) : 0, A = g || M && y.feasible && x > 1e-6, O = [], B = new Set();
					for (let e = 0; e < z; e++) {
						let t = y.bestAssign[e];
						t >= 0 && t !== b && B.add(m[t].guid), (t === b || t >= 0 && t !== P[e]) && O.push({
							slotInstanceId: G[e].slotInstanceId,
							buildingName: G[e].buildingName,
							slotLabel: G[e].label,
							kind: G[e].profileId,
							filledEmpty: P[e] < 0 && t >= 0,
							directPlacement: t === b,
							multGain: 0,
							secondsSaved: null,
							probGain: null
						});
					}
					let j = [];
					for (let e = 0; e < z; e++) {
						let t = ea.bestAssign[e];
						t >= 0 && !B.has(C[t].guid) && j.push(C[t].displayName);
					}
					let K = {
						strictlyBetter: A,
						coinDiff: Math.max(0, x),
						netCoinsAfter: y.netCoins,
						multGain: 0,
						staffedGain: y.bestAssign.filter((e) => e >= 0).length - ea.bestAssign.filter((e) => e >= 0).length,
						targetSlotKind: "coin-joint",
						targetSlotName: "本期可售净硬币",
						targetSlotSecondsSaved: null,
						targetSlotProbGain: null,
						benefitedSlots: O,
						freedPets: j
					};
					return D.set(c, K), K;
				}, E = m.length;
				for (let e = 0; e < E; e++) {
					e > 0 && e % 10 == 0 && (o += performance.now() - s, yield {
						stage: "capture",
						completed: e,
						total: E
					}, s = performance.now());
					let i = m[e];
					if (!h.some((e) => {
						let t = G[e], n = !t.petSizes?.length || t.petSizes.includes(i.sizeType), l = t.laborIds.some((e) => i.labor.some((t) => t.id === e));
						return n && l;
					})) {
						B++;
						continue;
					}
					O++;
					let n = K(i, "high");
					if (!n.strictlyBetter) continue;
					let l = K(i, "low"), r = C.filter((e) => e.speciesId === i.id).length;
					A.push({
						speciesId: i.id,
						title: i.title,
						iconographyNumber: i.iconographyNumber,
						image: i.image,
						labor: i.labor.map(t),
						ownedCount: r,
						captureMaps: i.captureMaps,
						captureHref: i.captureMaps.length > 0 ? `/pet/${i.id}#pet-capture` : null,
						onlyAtHighScore: !l.strictlyBetter && n.strictlyBetter,
						low: l,
						high: n,
						coinGainRange: {
							lowDiff: l.strictlyBetter ? l.coinDiff : 0,
							highDiff: n.coinDiff
						},
						materialGainRanges: [],
						probGainRanges: [],
						benefitedSlots: n.benefitedSlots,
						freedPets: n.freedPets
					});
				}
				A.sort((e, t) => t.coinGainRange.lowDiff - e.coinGainRange.lowDiff || t.coinGainRange.highDiff - e.coinGainRange.highDiff || e.speciesId.localeCompare(t.speciesId)), o += performance.now() - s;
				let L = [];
				return eE.captureSummary?.caveat && L.push(eE.captureSummary.caveat), N ? L.push("基线联算在搜索预算内未找到可行解（尚未证明供食不足或无解），暂不据此给出补抓解困结论。") : $ && L.push("部分补抓候选在搜索预算内未找到可行解（不代表已证供食不足），实际收益可能高于当前估计。"), {
					...eE,
					captureRecommendations: A,
					captureSummary: {
						...eE.captureSummary,
						unlockedWorldLevel: e,
						evaluatedSpeciesCount: O,
						excludedNonCapturableCount: y,
						skippedIneligibleSpeciesCount: B,
						status: A.length > 0 ? "has-gains" : "no-gain",
						caveat: L.length > 0 ? L.join(" ") : eE.captureSummary?.caveat ?? null
					},
					perfMs: {
						...eE.perfMs,
						captureMs: Number(o.toFixed(2)),
						totalMs: Number((eE.perfMs.totalMs + o).toFixed(2))
					}
				};
			}
			let m = [], h = 0, b = 0, g = new Set();
			for (let e = 0; e < z; e++) if (v.assignedPetBySlotIdx[e] >= 0 && g.add(v.assignedPetBySlotIdx[e]), "confirmed" === G[e].currentStatus && G[e].currentPetGuid) {
				let t = j.get(G[e].currentPetGuid);
				void 0 !== t && g.add(t);
			}
			for (let e = 0; e < z; e++) {
				let t = [];
				for (let i = 0; i < T; i++) !F.has(i) && H[e][i]?.eligible && t.push({
					p: i,
					cost: en({
						ev: H[e][i],
						slot: G[e],
						sIdx: e,
						goal: c,
						probSlotPositions: _,
						isKeptCurrent: !1,
						petRank: i,
						totalPets: T,
						totalSlots: z
					})
				});
				t.sort((e, t) => ee(e.cost.full, t.cost.full, e.cost.businessLen));
				let i = t[z]?.cost;
				for (let e = 0; e < t.length; e++) if (e <= z || i && 0 >= ee(t[e].cost.full, i.full, i.businessLen)) g.add(t[e].p);
				else break;
			}
			let I = [...g].sort((e, t) => e - t), k = I.map((e) => C[e]), x = Array.from({ length: z }, (e, t) => I.map((e) => H[t][e])), P = new Map(I.map((e, t) => [e, t])), A = new Map();
			for (let [e, t] of Y) A.set(e, t >= 0 ? P.get(t) : -1);
			let O = new Set();
			for (let e of F) P.has(e) && O.add(P.get(e));
			let B = Object.values(i.species), $ = B.filter((e) => e.capturable).sort((e, t) => Number(e.iconographyNumber || 999999) - Number(t.iconographyNumber || 999999) || e.id.localeCompare(t.id)), D = B.length - $.length, R = [];
			for (let e = 0; e < z; e++) Y.has(e) || R.push(e);
			let K = new Map(), E = G.map(() => new Map()), L = (e, s) => {
				let o = {};
				for (let i of e.labor.map(t)) o[i.id] = "low" === s ? i.min : i.max;
				let d = {
					guid: `999999999999999999999${e.id}`,
					speciesId: e.id,
					speciesTitle: e.title,
					displayName: `${e.title}（新捕捉）`,
					ordinal: "",
					level: null,
					image: e.image,
					sizeType: e.sizeType,
					speciesLabor: e.labor,
					scores: o,
					laborObserved: !0,
					missingLaborIds: [],
					talentObserved: !0,
					talentsByLabor: {},
					workBuildGuid: null,
					releaseLocked: !1,
					source: "capture-candidate"
				}, u = k.length, f = Array(z).fill(null), p = !1;
				for (let t = 0; t < z; t++) {
					if (Y.has(t)) continue;
					let s = G[t];
					if (s.petSizes?.length && !s.petSizes.includes(e.sizeType)) continue;
					let u = s.laborIds.map((e) => Object.hasOwn(o, e) ? o[e] : "-").join(","), c = s.profileId.startsWith("collection-") ? `${e.id}:${u}` : u, m = E[t];
					m.has(c) || m.set(c, et({
						slot: s,
						individual: d,
						assignmentIndex: i,
						productionData: n,
						homeCollectionData: l,
						unlockedTechIds: r,
						unlockedWorldBuffIds: a,
						playerLevel: w,
						manualScoreOverrides: {},
						manualTalentOverrides: {},
						validScores: M,
						talentsById: N,
						profilesById: q
					})), f[t] = m.get(c), f[t]?.eligible && (p = !0);
				}
				if (!p) return null;
				let m = [...k, d], y = f.map((e, t) => {
					if (!e?.eligible) return "";
					let i = G[t], n = "confirmed" === i.currentStatus && i.currentPetGuid === d.guid;
					return [...ei({
						ev: e,
						slot: i,
						sIdx: t,
						goal: c,
						probSlotPositions: _
					}), Number(n)].join(",");
				}).join("|");
				if (!K.has(y)) {
					let e = el({
						activeSlots: G,
						pets: m,
						evalMatrix: x.map((e, t) => [...e, f[t]]),
						emptyEvals: U,
						goal: c,
						probSlotPositions: _,
						lockedSlotToPetIdx: A,
						forbiddenPets: O,
						enablePruning: !1
					});
					K.set(y, e);
				}
				let h = K.get(y);
				if (!h) return null;
				let b = 0 > ee(h.totalCost, v.totalCost, v.businessLen);
				if ("high" === s && !b) return null;
				let g = h.assignedPetBySlotIdx.indexOf(u), I = new Map(), S = new Map(), P = 0, B = 0, j = null, $ = null, D = null, R = [], F = {}, L = new Set();
				for (let e = 0; e < z; e++) {
					let t = h.assignedPetBySlotIdx[e], i = t === u ? f[e] : t >= 0 ? x[e][t] : U[e];
					for (let [e, n] of (t >= 0 && t !== u && L.add(m[t].guid), t >= 0 && P++, B += i.comparableMultiplier || 0, Object.entries(i.materials || {}))) I.set(e, (I.get(e) || 0) + (n.perDay || 0)), S.set(e, (S.get(e) || 0) + (n.wholeBatchPerDay || 0));
					let n = v.assignedPetBySlotIdx[e] >= 0 ? H[e][v.assignedPetBySlotIdx[e]] : U[e];
					"priority-slot" === c.type && G[e].slotInstanceId === c.slotInstanceId && ($ = n, j = i, D = {
						kind: i.kind,
						buildingName: G[e].buildingName,
						slotLabel: G[e].label
					});
					let l = "probability" === i.kind && (null != n.probability || null != i.probability) ? (i.probability || 0) - (n.probability || 0) : null;
					null !== l && Math.abs(l) > 1e-6 && (F[G[e].slotInstanceId] = {
						slotInstanceId: G[e].slotInstanceId,
						buildingName: G[e].buildingName,
						slotLabel: G[e].label,
						diff: l
					});
					let r = null != n.finalSeconds && null != i.finalSeconds ? n.finalSeconds - i.finalSeconds : null;
					(t === u || (i.comparableMultiplier || 0) - (n.comparableMultiplier || 0) > 1e-6 || null !== l && l > 1e-6 || null !== r && r > 0) && R.push({
						slotInstanceId: G[e].slotInstanceId,
						buildingName: G[e].buildingName,
						slotLabel: G[e].label,
						kind: i.kind,
						filledEmpty: v.assignedPetBySlotIdx[e] < 0 && t >= 0 && G[e].needsWorker,
						directPlacement: t === u,
						multGain: (i.comparableMultiplier || 0) - (n.comparableMultiplier || 0),
						secondsSaved: r,
						probGain: l
					});
				}
				let W = [];
				for (let e = 0; e < z; e++) {
					let t = v.assignedPetBySlotIdx[e];
					t >= 0 && !L.has(C[t].guid) && W.push(C[t].displayName);
				}
				let T = {};
				for (let e of new Set([...eg.keys(), ...I.keys()])) {
					let t = (I.get(e) || 0) - (eg.get(e) || 0), i = (S.get(e) || 0) - (eS.get(e) || 0);
					(Math.abs(t) > 1e-6 || Math.abs(i) > 1e-6) && (T[e] = {
						diff: t,
						wholeDiff: i,
						after: I.get(e) || 0
					});
				}
				let V = Array(v.businessLen);
				for (let e = 0; e < v.businessLen; e++) V[e] = v.totalCost[e] - h.totalCost[e];
				return {
					strictlyBetter: b,
					gainVec: V,
					candSlotIdx: g,
					assignedSlot: g >= 0 ? {
						slotInstanceId: G[g].slotInstanceId,
						buildingName: G[g].buildingName,
						slotLabel: G[g].label
					} : null,
					staffedGain: P - ec,
					multGain: B - ey,
					matGains: T,
					probGainsBySlot: F,
					benefitedSlots: R,
					freedPets: [...new Set(W)],
					targetSlotKind: D?.kind ?? null,
					targetSlotName: D ? `${D.buildingName}\xb7${D.slotLabel}` : null,
					targetSlotSecondsSaved: $?.finalSeconds != null && j?.finalSeconds != null ? $.finalSeconds - j.finalSeconds : null,
					targetSlotProbGain: $?.probability != null || j?.probability != null ? (j?.probability || 0) - ($?.probability || 0) : null
				};
			};
			for (let [e, n] of $.entries()) {
				if (e % 12 == 0 && (o += performance.now() - s, yield {
					stage: "capture",
					completed: e,
					total: $.length
				}, s = performance.now()), !R.some((e) => {
					let t = G[e], i = !t.petSizes?.length || t.petSizes.includes(n.sizeType), l = t.laborIds.some((e) => n.labor.some((t) => t.id === e));
					return i && l;
				})) {
					b++;
					continue;
				}
				h++;
				let l = L(n, "high");
				if (!l || !l.strictlyBetter) continue;
				let r = L(n, "low"), a = !r?.strictlyBetter && l.strictlyBetter, d = [...new Set([...Object.keys(r?.matGains || {}), ...Object.keys(l.matGains || {})])].sort().map((e) => ({
					key: e,
					name: i.resourceNames?.[e]?.name || e,
					lowDiff: r?.matGains?.[e]?.diff ?? 0,
					highDiff: l.matGains?.[e]?.diff ?? 0,
					lowWholeDiff: r?.matGains?.[e]?.wholeDiff ?? 0,
					highWholeDiff: l.matGains?.[e]?.wholeDiff ?? 0
				})), u = [...new Set([...Object.keys(r?.probGainsBySlot || {}), ...Object.keys(l.probGainsBySlot || {})])].sort().map((e) => {
					let t = l.probGainsBySlot?.[e] || r?.probGainsBySlot?.[e];
					return {
						slotInstanceId: e,
						buildingName: t.buildingName,
						slotLabel: t.slotLabel,
						lowDiff: r?.probGainsBySlot?.[e]?.diff ?? 0,
						highDiff: l.probGainsBySlot?.[e]?.diff ?? 0
					};
				}), c = C.filter((e) => e.speciesId === n.id).length;
				m.push({
					speciesId: n.id,
					title: n.title,
					iconographyNumber: n.iconographyNumber,
					image: n.image,
					labor: n.labor.map(t),
					ownedCount: c,
					captureMaps: n.captureMaps,
					captureHref: n.captureMaps.length > 0 ? `/pet/${n.id}#pet-capture` : null,
					onlyAtHighScore: a,
					low: r,
					high: l,
					materialGainRanges: d,
					probGainRanges: u,
					benefitedSlots: l.benefitedSlots,
					freedPets: l.freedPets
				});
			}
			return m.sort((e, t) => {
				let i = e.low?.strictlyBetter ? e.low.gainVec : X(v.businessLen), n = ee(t.low?.strictlyBetter ? t.low.gainVec : X(v.businessLen), i);
				if (0 !== n) return n;
				let l = ee(t.high.gainVec, e.high.gainVec);
				return 0 !== l ? l : e.speciesId.localeCompare(t.speciesId);
			}), o += performance.now() - s, {
				...eE,
				captureRecommendations: m,
				captureSummary: {
					...eE.captureSummary,
					unlockedWorldLevel: e,
					evaluatedSpeciesCount: h,
					excludedNonCapturableCount: D,
					skippedIneligibleSpeciesCount: b,
					status: m.length > 0 ? "has-gains" : "no-gain"
				},
				perfMs: {
					...eE.perfMs,
					captureMs: Number(o.toFixed(2)),
					totalMs: Number((eE.perfMs.totalMs + o).toFixed(2))
				}
			};
		}
		let eN = G.filter((e) => !0 === e.missingFromBackpack && "unconfirmed" === e.currentStatus).map((e) => ({
			slotInstanceId: e.slotInstanceId,
			buildingGuid: e.buildingGuid,
			buildingName: e.buildingName,
			slotLabel: e.label,
			petGuid: e.referencedPetGuid || null,
			scope: "selected"
		})), eq = p ? (I || []).map((e) => ({
			slotInstanceId: e.slotInstanceId,
			buildingGuid: e.buildingGuid,
			buildingName: e.buildingName,
			slotLabel: e.slotLabel,
			petGuid: e.petGuid,
			scope: "outside-released"
		})) : [], eA = [...eN, ...eq], eO = new Map((n?.labor || []).map((e) => [String(e.id), e.name])), eB = new Map();
		for (let e = 0; e < z; e++) {
			if (Y.has(e)) continue;
			let t = G[e];
			for (let i = 0; i < T; i++) {
				if (F.has(i) || Q.has(i)) continue;
				let n = H[e][i];
				if (n?.eligible === !1 && n?.reason === "missing-score") {
					let e = C[i], l = eB.get(e.guid);
					if (!l) {
						let t = G.some((t) => "confirmed" === t.currentStatus && t.currentPetGuid === e.guid), i = p && W.has(e.guid);
						l = {
							guid: e.guid,
							displayName: e.displayName,
							speciesId: e.speciesId,
							missingLaborIds: new Set(),
							affectedSlotIds: new Set(),
							affectedBuildingNames: new Set(),
							scope: t ? "selected-current" : i ? "outside-released" : "pool"
						}, eB.set(e.guid, l);
					}
					for (let e of n.missingLaborIds || []) l.missingLaborIds.add(String(e));
					l.affectedSlotIds.add(t.slotInstanceId), l.affectedBuildingNames.add(t.buildingName);
				}
			}
		}
		let eG = [...eB.values()].map((e) => {
			let t = [...e.missingLaborIds].sort();
			return {
				guid: e.guid,
				displayName: e.displayName,
				speciesId: e.speciesId,
				missingLaborIds: t,
				missingLaborNames: t.map((e) => eO.get(e) || `工种${e}`),
				affectedSlotIds: [...e.affectedSlotIds].sort(),
				affectedBuildingNames: [...e.affectedBuildingNames],
				scope: e.scope
			};
		}), eC = eA.length > 0, ej = eG.length > 0, e$ = eC || ej, eD = [];
		eC && eD.push(`有 ${eA.length} 个在岗个体仅在建筑记录中出现、未在当前背包数据中找到（${eA.map((e) => `${e.buildingName} GUID ${e.petGuid || "未知"}`).join("；")}）`), ej && eD.push(`有 ${eG.length} 只参选奇波缺少所选建筑所需工种评分（${eG.map((e) => `${e.displayName}缺${e.missingLaborNames.join("/")}评分${"outside-released" === e.scope ? "（已释放）" : ""}`).join("；")}）`);
		let eR = e$ ? `${eD.join("；")}。以下补抓对比仅以当前已有可评分且在背包中的奇波最优组合为基线（并非完整背包净增），未计入基线的个体可能缩小实际补抓提升；请先在「待补」中补录评分或同步完整背包后复核。` : null, eK = "u" > typeof performance ? performance.now() : Date.now(), eE = {
			goal: c,
			playerLevel: w,
			slots: eu,
			lockConflicts: Z,
			...ea ? { jointCoin: ea } : {},
			summary: {
				totalSlots: z,
				staffedCount: ec,
				activeWorkingCount: ef,
				changedCount: ep,
				allCurrentComparable: eh,
				comparableMultiplierBefore: eh ? em : null,
				comparableMultiplierAfter: ey,
				materialDeltas: ex,
				protectedOutsideCount: L.size,
				missingBackpackOccupants: eN,
				releasedOutsideMissingOccupants: eq,
				missingScorePets: eG,
				missingScoreWarning: ej,
				incompletePoolWarning: e$
			},
			backpack: ew,
			captureRecommendations: [],
			captureSummary: {
				evaluatedSpeciesCount: 0,
				excludedNonCapturableCount: 0,
				skippedIneligibleSpeciesCount: 0,
				incompleteBackpackWarning: e$,
				missingScoreWarning: ej,
				baselineScope: e$ ? "scored-subset-only" : "complete",
				missingOccupantSlots: eA,
				missingScorePets: eG,
				caveat: eR,
				status: 0 === z ? "no-eligible-slots" : "no-gain"
			},
			perfMs: {
				solveMs: Number((es - P).toFixed(2)),
				captureMs: 0,
				totalMs: Number((eK - P).toFixed(2)),
				slotCount: z,
				individualCount: T,
				candidateEdgeCount: v.edgeCount
			}
		};
		return {
			plan: eE,
			calculateCapture: function(e) {
				let t = eM(e), i = t.next();
				for (; !i.done;) i = t.next();
				return i.value;
			},
			captureSteps: eM
		};
	};
	return compute(snapshot).plan.jointCoin;
}
