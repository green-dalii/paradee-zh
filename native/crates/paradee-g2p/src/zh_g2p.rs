//! Exact port of `scripts/browser_g2p/g2p.mjs` (Mandarin jieba + posseg HMM + finalseg HMM +
//! pypinyin forward max-match + tone_sandhi + merge_erhua + ZH_MAP).
//!
//! Target gate: 100.00% char-for-char parity with Python `scripts/paradee_zh.py` on 16,589 sentences.

use crate::b1;
use crate::pg2p::{G2pDb, KvQuery};
use crate::zh_tn::{cn2an_transform, is_py_space, map_punctuation, normalize_text, py_strip};
use std::collections::HashMap;

pub(crate) struct ZhToken {
    pub text: String,
    pub tag: String,
    pub whitespace: String,
    pub phonemes: Option<String>,
    pub pre_finals: Vec<String>,
}

const UNK: &str = "❓";
const MIN_FLOAT: f64 = -3.14e100;

const HANS_RANGES: &[(u32, u32)] = &[
    (0x3007, 0x3007),
    (0xe815, 0xe864),
    (0xfa18, 0xfa18),
    (0x3400, 0x4dbf),
    (0x4e00, 0x9fff),
    (0xf900, 0xfaff),
    (0x20000, 0x2a6df),
    (0x2a703, 0x2b73f),
    (0x2b740, 0x2b81d),
    (0x2b825, 0x2bf6e),
    (0x2c029, 0x2ce93),
    (0x2d016, 0x2d016),
    (0x2d11b, 0x2ebd9),
    (0x2f80a, 0x2fa1f),
    (0x30000, 0x3134a),
    (0x300f7, 0x31288),
    (0x30edd, 0x30edd),
    (0x30ede, 0x30ede),
    (0x31350, 0x32389),
];

#[inline]
pub fn is_hans_char(c: char) -> bool {
    let o = c as u32;
    HANS_RANGES.iter().any(|&(lo, hi)| o >= lo && o <= hi)
}

#[inline]
fn is_han_4e00_9fd5(c: char) -> bool {
    matches!(c as u32, 0x4E00..=0x9FD5)
}

#[inline]
fn is_han_internal_char(c: char) -> bool {
    is_han_4e00_9fd5(c)
        || c.is_ascii_alphanumeric()
        || matches!(c, '+' | '#' | '&' | '.' | '_')
}

#[inline]
fn is_han_default_char(c: char) -> bool {
    is_han_internal_char(c) || c == '%' || c == '-'
}

#[inline]
fn is_frontend_punc(s: &str) -> bool {
    let mut it = s.chars();
    match (it.next(), it.next()) {
        (Some(c), None) => ";:,.!?—…\"()“”".contains(c),
        _ => false,
    }
}

#[inline]
fn is_sandhi_punc(c: char) -> bool {
    "、：，；。？！“”‘’':,;.?!".contains(c)
}

pub(crate) fn zh_map(tok: &str) -> Option<&'static str> {
    Some(match tok {
        "b" => "ㄅ", "p" => "ㄆ", "m" => "ㄇ", "f" => "ㄈ", "d" => "ㄉ", "t" => "ㄊ",
        "n" => "ㄋ", "l" => "ㄌ", "g" => "ㄍ", "k" => "ㄎ", "h" => "ㄏ", "j" => "ㄐ",
        "q" => "ㄑ", "x" => "ㄒ", "zh" => "ㄓ", "ch" => "ㄔ", "sh" => "ㄕ", "r" => "ㄖ",
        "z" => "ㄗ", "c" => "ㄘ", "s" => "ㄙ", "a" => "ㄚ", "o" => "ㄛ", "e" => "ㄜ",
        "ie" => "ㄝ", "ai" => "ㄞ", "ei" => "ㄟ", "ao" => "ㄠ", "ou" => "ㄡ", "an" => "ㄢ",
        "en" => "ㄣ", "ang" => "ㄤ", "eng" => "ㄥ", "er" => "ㄦ", "i" => "ㄧ", "u" => "ㄨ",
        "v" => "ㄩ", "ii" => "ㄭ", "iii" => "十", "ve" => "月", "ia" => "压", "ian" => "言",
        "iang" => "阳", "iao" => "要", "in" => "阴", "ing" => "应", "iong" => "用",
        "iou" => "又", "ong" => "中", "ua" => "穵", "uai" => "外", "uan" => "万",
        "uang" => "王", "uei" => "为", "uen" => "文", "ueng" => "瓮", "uo" => "我",
        "van" => "元", "vn" => "云",
        ";" => ";", ":" => ":", "," => ",", "." => ".", "!" => "!", "?" => "?",
        "/" => "/", "—" => "—", "…" => "…", "\"" => "\"", "(" => "(", ")" => ")",
        "“" => "“", "”" => "”", " " => " ", "1" => "1", "2" => "2", "3" => "3",
        "4" => "4", "5" => "5", "R" => "R",
        _ => return None,
    })
}

const MUST_NEURAL_STR: &str = "\
麻烦 麻利 鸳鸯 高粱 骨头 骆驼 马虎 首饰 馒头 馄饨 风筝 难为 队伍 阔气 闺女 门道 锄头 铺盖 铃铛 铁匠 \
钥匙 里脊 里头 部分 那么 道士 造化 迷糊 连累 这么 这个 运气 过去 软和 转悠 踏实 跳蚤 跟头 趔趄 财主 \
豆腐 讲究 记性 记号 认识 规矩 见识 裁缝 补丁 衣裳 衣服 衙门 街坊 行李 行当 蛤蟆 蘑菇 薄荷 葫芦 葡萄 \
萝卜 荸荠 苗条 苗头 苍蝇 芝麻 舒服 舒坦 舌头 自在 膏药 脾气 脑袋 脊梁 能耐 胳膊 胭脂 胡萝 胡琴 胡同 \
聪明 耽误 耽搁 耷拉 耳朵 老爷 老实 老婆 戏弄 将军 翻腾 罗嗦 罐头 编辑 结实 红火 累赘 糨糊 糊涂 精神 \
粮食 簸箕 篱笆 算计 算盘 答应 笤帚 笑语 笑话 窟窿 窝囊 窗户 稳当 稀罕 称呼 秧歌 秀气 秀才 福气 祖宗 \
砚台 码头 石榴 石头 石匠 知识 眼睛 眯缝 眨巴 眉毛 相声 盘算 白净 痢疾 痛快 疟疾 疙瘩 疏忽 畜生 生意 \
甘蔗 琵琶 琢磨 琉璃 玻璃 玫瑰 玄乎 狐狸 状元 特务 牲口 牙碜 牌楼 爽快 爱人 热闹 烧饼 烟筒 烂糊 点心 \
炊帚 灯笼 火候 漂亮 滑溜 溜达 温和 清楚 消息 浪头 活泼 比方 正经 欺负 模糊 槟榔 棺材 棒槌 棉花 核桃 \
栅栏 柴火 架势 枕头 枇杷 机灵 本事 木头 木匠 朋友 月饼 月亮 暖和 明白 时候 新鲜 故事 收拾 收成 提防 \
挖苦 挑剔 指甲 指头 拾掇 拳头 拨弄 招牌 招呼 抬举 护士 折腾 扫帚 打量 打算 打扮 打听 打发 扎实 扁担 \
戒指 懒得 意识 意思 悟性 怪物 思量 怎么 念头 念叨 别人 快活 忙活 志气 心思 得罪 张罗 弟兄 开通 应酬 \
庄稼 干事 帮手 帐篷 希罕 师父 师傅 巴结 巴掌 差事 工夫 岁数 屁股 尾巴 少爷 小气 小伙 将就 对头 对付 \
寡妇 家伙 客气 实在 官司 学问 字号 嫁妆 媳妇 媒人 婆家 娘家 委屈 姑娘 姐夫 妯娌 妥当 妖精 奴才 女婿 \
头发 太阳 大爷 大方 大意 大夫 多少 多么 外甥 壮实 地道 地方 在乎 困难 嘴巴 嘱咐 嘟囔 嘀咕 喜欢 喇嘛 \
喇叭 商量 唾沫 哑巴 哈欠 哆嗦 咳嗽 和尚 告诉 告示 含糊 吓唬 后头 名字 名堂 合同 吆喝 叫唤 口袋 厚道 \
厉害 千斤 包袱 包涵 匀称 勤快 动静 动弹 功夫 力气 前头 刺猬 刺激 别扭 利落 利索 利害 分析 出息 凑合 \
凉快 冷战 冤枉 冒失 养活 关系 先生 兄弟 便宜 使唤 佩服 作坊 体面 位置 似的 伙计 休息 什么 人家 亲戚 \
亲家 交情 云彩 事情 买卖 主意 丫头 丧气 两口 东西 东家 世故 不由 下水 下巴 上头 上司 丈夫 丈人 一辈 \
那个 菩萨 父亲 母亲 咕噜 邋遢 费用 冤家 甜头 介绍 荒唐 大人 泥鳅 幸福 熟悉 计划 扑腾 蜡烛 姥爷 照顾 \
喉咙 吉他 弄堂 蚂蚱 凤凰 拖沓 寒碜 糟蹋 倒腾 报复 逻辑 盘缠 喽啰 牢骚 咖喱 扫把 惦记";

const MUST_NOT_NEURAL_STR: &str = "\
男子 女子 分子 原子 量子 莲子 石子 瓜子 电子 人人 虎虎 幺幺 干嘛 学子 哈哈 数数 袅袅 局地 以下 娃哈哈 \
花花草草 留得 耕地 想想 熙熙 攘攘 卵子 死死 冉冉 恳恳 佼佼 吵吵 打打 考考 整整 莘莘 落地 算子 家家户户 青青";

const MUST_ERHUA: &[&str] = &["小院儿", "胡同儿", "范儿", "老汉儿", "撒欢儿", "寻老礼儿", "妥妥儿", "媳妇儿"];

const NOT_ERHUA_STR: &str = "\
虐儿 为儿 护儿 瞒儿 救儿 替儿 有儿 一儿 我儿 俺儿 妻儿 拐儿 聋儿 乞儿 患儿 幼儿 孤儿 婴儿 婴幼儿 \
连体儿 脑瘫儿 流浪儿 体弱儿 混血儿 蜜雪儿 舫儿 祖儿 美儿 应采儿 可儿 侄儿 孙儿 侄孙儿 女儿 男儿 \
红孩儿 花儿 虫儿 马儿 鸟儿 猪儿 猫儿 狗儿 少儿";

fn is_must_neural(w: &str) -> bool {
    MUST_NEURAL_STR.split(' ').any(|x| x == w)
}

fn is_must_not_neural(w: &str) -> bool {
    MUST_NOT_NEURAL_STR.split(' ').any(|x| x == w)
}

fn is_not_erhua(w: &str) -> bool {
    NOT_ERHUA_STR.split(' ').any(|x| x == w)
}

fn last_n_chars(s: &str, n: usize) -> &str {
    let mut idx = s.len();
    let mut cnt = 0;
    for (bi, _) in s.char_indices().rev() {
        idx = bi;
        cnt += 1;
        if cnt == n {
            break;
        }
    }
    &s[idx..]
}

fn set_tone(fin: &mut String, tone: char) {
    if !fin.is_empty() {
        fin.pop();
    }
    fin.push(tone);
}

// ------------------------------------------------------------------ jieba port (zero HashMap!)

fn split_by_pred<F: Fn(char) -> bool>(s: &str, pred: F) -> Vec<(String, bool)> {
    // Returns alternating (slice, is_match) matching Python re.split with one capturing group
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut cur_match = false;
    let mut first = true;
    for c in s.chars() {
        let m = pred(c);
        if first {
            if m {
                out.push((String::new(), false));
            }
            cur_match = m;
            cur.push(c);
            first = false;
        } else if m == cur_match {
            cur.push(c);
        } else {
            out.push((std::mem::take(&mut cur), cur_match));
            cur_match = m;
            cur.push(c);
        }
    }
    if !first {
        out.push((cur, cur_match));
    }
    out
}

/// Split by `(\r\n | PY_SPACE_CLS)`.
fn split_skip_internal(s: &str) -> Vec<(String, bool)> {
    let chars: Vec<char> = s.chars().collect();
    let mut out = Vec::new();
    let mut buf = String::new();
    let mut i = 0;
    while i < chars.len() {
        if chars[i] == '\r' && i + 1 < chars.len() && chars[i + 1] == '\n' {
            out.push((std::mem::take(&mut buf), false));
            out.push(("\r\n".to_string(), true));
            i += 2;
        } else if is_py_space(chars[i]) {
            out.push((std::mem::take(&mut buf), false));
            out.push((chars[i].to_string(), true));
            i += 1;
        } else {
            buf.push(chars[i]);
            i += 1;
        }
    }
    out.push((buf, false));
    out
}

/// Split by `([.0-9]+|[a-zA-Z0-9]+)`.
fn split_skip_detail(s: &str) -> Vec<String> {
    let b = s.as_bytes();
    let mut out = Vec::new();
    let mut last = 0usize;
    let mut i = 0usize;
    while i < b.len() {
        if b[i] == b'.' || b[i].is_ascii_digit() {
            let mut j = i;
            while j < b.len() && (b[j] == b'.' || b[j].is_ascii_digit()) {
                j += 1;
            }
            out.push(s[last..i].to_string());
            out.push(s[i..j].to_string());
            last = j;
            i = j;
        } else if b[i].is_ascii_alphanumeric() {
            let mut j = i;
            while j < b.len() && b[j].is_ascii_alphanumeric() {
                j += 1;
            }
            out.push(s[last..i].to_string());
            out.push(s[i..j].to_string());
            last = j;
            i = j;
        } else {
            let ch = s[i..].chars().next().unwrap();
            i += ch.len_utf8();
        }
    }
    out.push(s[last..].to_string());
    out
}

/// Split by `([a-zA-Z0-9]+(?:\.\d+)?%?)`.
fn split_fin_skip(s: &str) -> Vec<String> {
    let b = s.as_bytes();
    let mut out = Vec::new();
    let mut last = 0usize;
    let mut i = 0usize;
    while i < b.len() {
        if b[i].is_ascii_alphanumeric() {
            let mut j = i;
            while j < b.len() && b[j].is_ascii_alphanumeric() {
                j += 1;
            }
            if j + 1 < b.len() && b[j] == b'.' && b[j + 1].is_ascii_digit() {
                j += 1;
                while j < b.len() && b[j].is_ascii_digit() {
                    j += 1;
                }
            }
            if j < b.len() && b[j] == b'%' {
                j += 1;
            }
            out.push(s[last..i].to_string());
            out.push(s[i..j].to_string());
            last = j;
            i = j;
        } else {
            let ch = s[i..].chars().next().unwrap();
            i += ch.len_utf8();
        }
    }
    out.push(s[last..].to_string());
    out
}

fn jieba_dag_and_route(db: &G2pDb, chars: &[char], byte_offs: &[usize], sentence: &str) -> Vec<(f64, usize)> {
    let n = chars.len();
    let mut dag: Vec<Vec<(usize, u32)>> = vec![Vec::new(); n];
    for k in 0..n {
        let mut i = k;
        while i < n {
            let frag = &sentence[byte_offs[k]..byte_offs[i + 1]];
            let (exact, has_longer) = db.jieba_query_prefix(frag);
            if let Some((freq, _)) = exact {
                if freq > 0 {
                    dag[k].push((i, freq));
                }
            }
            if !has_longer {
                break;
            }
            i += 1;
        }
        if dag[k].is_empty() {
            dag[k].push((k, 1));
        }
    }
    let mut route = vec![(0.0f64, 0usize); n + 1];
    let logtotal = db.jieba_total_freq.ln();
    for idx in (0..n).rev() {
        let mut best = f64::NEG_INFINITY;
        let mut best_x = 0usize;
        let mut first = true;
        for &(x, fr_raw) in &dag[idx] {
            let fr = if fr_raw == 0 { 1.0 } else { fr_raw as f64 };
            let v = fr.ln() - logtotal + route[x + 1].0;
            if first || v > best || (v == best && x > best_x) {
                best = v;
                best_x = x;
                first = false;
            }
        }
        route[idx] = (best, best_x);
    }
    route
}

fn posseg_viterbi(db: &G2pDb, obs: &[char]) -> Vec<(char, String)> {
    let hm = &db.posseg_hmm;
    let n_st = hm.states.len();
    let all_states: Vec<u16> = (0..n_st as u16).collect();
    let first: &[u16] = hm.cst_for(obs[0]).unwrap_or(&all_states);

    let mut vs: Vec<HashMap<u16, f64>> = Vec::with_capacity(obs.len());
    let mut mps: Vec<HashMap<u16, u16>> = Vec::with_capacity(obs.len());

    let mut v0 = HashMap::with_capacity(first.len());
    let mut mp0 = HashMap::with_capacity(first.len());
    for &y in first {
        let em = hm.emit_prob(y as usize, obs[0]).unwrap_or(MIN_FLOAT);
        v0.insert(y, hm.start[y as usize] + em);
        mp0.insert(y, u16::MAX);
    }
    vs.push(v0);
    mps.push(mp0);

    let mut in_expect = vec![false; n_st];
    for t in 1..obs.len() {
        let prev_all = &mps[t - 1];
        let mut prev_states: Vec<u16> = prev_all
            .keys()
            .copied()
            .filter(|&x| !hm.trans_for(x as usize).is_empty())
            .collect();
        prev_states.sort_unstable();

        in_expect.fill(false);
        let mut expect_list = Vec::new();
        for &x in &prev_states {
            for &(y, _) in hm.trans_for(x as usize) {
                if !in_expect[y as usize] {
                    in_expect[y as usize] = true;
                    expect_list.push(y);
                }
            }
        }

        let cand: &[u16] = hm.cst_for(obs[t]).unwrap_or(&all_states);
        let obs_states: Vec<u16> = cand.iter().copied().filter(|&y| in_expect[y as usize]).collect();
        let states: Vec<u16> = if !obs_states.is_empty() {
            obs_states
        } else if !expect_list.is_empty() {
            expect_list
        } else {
            all_states.clone()
        };

        let mut vn = HashMap::with_capacity(states.len());
        let mut mpn = HashMap::with_capacity(states.len());
        let prev_v = &vs[t - 1];
        for &y in &states {
            let em = hm.emit_prob(y as usize, obs[t]).unwrap_or(MIN_FLOAT);
            let mut best_p = f64::NEG_INFINITY;
            let mut best_s = None;
            for &y0 in &prev_states {
                let tr = hm.trans_prob(y0 as usize, y).unwrap_or(f64::NEG_INFINITY);
                let p = prev_v[&y0] + tr + em;
                if best_s.is_none() || p > best_p || (p == best_p && y0 > best_s.unwrap()) {
                    best_p = p;
                    best_s = Some(y0);
                }
            }
            vn.insert(y, best_p);
            mpn.insert(y, best_s.unwrap());
        }
        vs.push(vn);
        mps.push(mpn);
    }

    let last = vs.last().unwrap();
    let mut best_p = f64::NEG_INFINITY;
    let mut best_s = None;
    for (&y, &p) in last {
        if best_s.is_none() || p > best_p || (p == best_p && y > best_s.unwrap()) {
            best_p = p;
            best_s = Some(y);
        }
    }
    let mut route = vec![('S', String::new()); obs.len()];
    let mut st = best_s.unwrap();
    for i in (0..obs.len()).rev() {
        let st_str = &hm.states[st as usize];
        let mut it = st_str.chars();
        let bmes = it.next().unwrap();
        let pos_tag: String = it.collect();
        route[i] = (bmes, pos_tag);
        st = mps[i][&st];
    }
    route
}

fn posseg_cut_block(db: &G2pDb, blk: &str) -> Vec<(String, String)> {
    let obs: Vec<char> = blk.chars().collect();
    if obs.is_empty() {
        return Vec::new();
    }
    let pos_list = posseg_viterbi(db, &obs);
    let mut out = Vec::new();
    let mut begin = 0usize;
    let mut nexti = 0usize;
    for i in 0..obs.len() {
        let bmes = pos_list[i].0;
        if bmes == 'B' {
            begin = i;
        } else if bmes == 'E' {
            let w: String = obs[begin..=i].iter().collect();
            out.push((w, pos_list[i].1.clone()));
            nexti = i + 1;
        } else if bmes == 'S' {
            out.push((obs[i].to_string(), pos_list[i].1.clone()));
            nexti = i + 1;
        }
    }
    if nexti < obs.len() {
        let w: String = obs[nexti..].iter().collect();
        out.push((w, pos_list[nexti].1.clone()));
    }
    out
}

fn finalseg_viterbi(db: &G2pDb, obs: &[char]) -> Vec<usize> {
    // States: 0=B, 1=E, 2=M, 3=S (lexicographically sorted: B < E < M < S)
    const PREV_STATUS: [[usize; 2]; 4] = [
        [1, 3], // B <- E, S
        [0, 2], // E <- B, M
        [2, 0], // M <- M, B
        [3, 1], // S <- S, E
    ];
    let fm = &db.finalseg_hmm;
    let mut v = [0.0f64; 4];
    let mut path: [Vec<usize>; 4] = [Vec::new(), Vec::new(), Vec::new(), Vec::new()];
    for y in 0..4 {
        v[y] = fm.start[y] + fm.emit_prob(y, obs[0]).unwrap_or(MIN_FLOAT);
        path[y].push(y);
    }
    for &ch in &obs[1..] {
        let mut vn = [0.0f64; 4];
        let mut np: [Vec<usize>; 4] = [Vec::new(), Vec::new(), Vec::new(), Vec::new()];
        for y in 0..4 {
            let em = fm.emit_prob(y, ch).unwrap_or(MIN_FLOAT);
            let mut best_p = f64::NEG_INFINITY;
            let mut best_s = None;
            for &y0 in &PREV_STATUS[y] {
                let tr = fm.trans[y0][y].unwrap_or(MIN_FLOAT);
                let p = v[y0] + tr + em;
                if best_s.is_none() || p > best_p || (p == best_p && y0 > best_s.unwrap()) {
                    best_p = p;
                    best_s = Some(y0);
                }
            }
            let bs = best_s.unwrap();
            vn[y] = best_p;
            let mut pth = path[bs].clone();
            pth.push(y);
            np[y] = pth;
        }
        v = vn;
        path = np;
    }
    // Compare E (1) vs S (3): S > E on tie
    let best_end = if v[3] >= v[1] { 3 } else { 1 };
    path[best_end].clone()
}

fn finalseg_cut(db: &G2pDb, sentence: &str) -> Vec<String> {
    let mut out = Vec::new();
    for (blk, is_han) in split_by_pred(sentence, is_han_4e00_9fd5) {
        if blk.is_empty() {
            continue;
        }
        if is_han {
            let obs: Vec<char> = blk.chars().collect();
            let pos_list = finalseg_viterbi(db, &obs);
            let mut begin = 0usize;
            let mut nexti = 0usize;
            for i in 0..obs.len() {
                match pos_list[i] {
                    0 => begin = i,
                    1 => {
                        out.push(obs[begin..=i].iter().collect());
                        nexti = i + 1;
                    }
                    3 => {
                        out.push(obs[i].to_string());
                        nexti = i + 1;
                    }
                    _ => {}
                }
            }
            if nexti < obs.len() {
                out.push(obs[nexti..].iter().collect());
            }
        } else {
            for x in split_fin_skip(&blk) {
                if !x.is_empty() {
                    out.push(x);
                }
            }
        }
    }
    out
}

fn jieba_cut_detail(db: &G2pDb, sentence: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for (blk, is_han) in split_by_pred(sentence, is_han_4e00_9fd5) {
        if blk.is_empty() {
            continue;
        }
        if is_han {
            out.extend(posseg_cut_block(db, &blk));
        } else {
            for x in split_skip_detail(&blk) {
                if x.is_empty() {
                    continue;
                }
                let first = x.as_bytes()[0];
                let tag = if first == b'.' || first.is_ascii_digit() {
                    "m"
                } else if first.is_ascii_alphanumeric() {
                    "eng"
                } else {
                    "x"
                };
                out.push((x, tag.to_string()));
            }
        }
    }
    out
}

fn char_offsets(s: &str) -> (Vec<char>, Vec<usize>) {
    let mut chars = Vec::new();
    let mut offs = Vec::new();
    for (i, c) in s.char_indices() {
        chars.push(c);
        offs.push(i);
    }
    offs.push(s.len());
    (chars, offs)
}

fn jieba_cut_dag(db: &G2pDb, sentence: &str, out: &mut Vec<(String, String)>) {
    let (chars, offs) = char_offsets(sentence);
    let n = chars.len();
    if n == 0 {
        return;
    }
    let route = jieba_dag_and_route(db, &chars, &offs, sentence);
    let mut x = 0usize;
    let mut buf = String::new();
    let flush_buf = |buf: &mut String, out: &mut Vec<(String, String)>| {
        if buf.is_empty() {
            return;
        }
        let bchars: Vec<char> = buf.chars().collect();
        if bchars.len() == 1 {
            let tag = db.jieba_get(buf).map(|(_, t)| t).unwrap_or("x");
            out.push((std::mem::take(buf), tag.to_string()));
        } else if db.jieba_get(buf).map(|(f, _)| f).unwrap_or(0) == 0 {
            out.extend(jieba_cut_detail(db, buf));
            buf.clear();
        } else {
            for ch in bchars {
                let s = ch.to_string();
                let tag = db.jieba_get(&s).map(|(_, t)| t).unwrap_or("x");
                out.push((s, tag.to_string()));
            }
            buf.clear();
        }
    };
    while x < n {
        let y = route[x].1 + 1;
        let lw = &sentence[offs[x]..offs[y]];
        if y - x == 1 {
            buf.push_str(lw);
        } else {
            flush_buf(&mut buf, out);
            let tag = db.jieba_get(lw).map(|(_, t)| t).unwrap_or("x");
            out.push((lw.to_string(), tag.to_string()));
        }
        x = y;
    }
    flush_buf(&mut buf, out);
}

pub fn jieba_lcut(db: &G2pDb, sentence: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for (blk, is_han) in split_by_pred(sentence, is_han_internal_char) {
        if blk.is_empty() {
            continue;
        }
        if is_han {
            jieba_cut_dag(db, &blk, &mut out);
        } else {
            for (x, is_skip) in split_skip_internal(&blk) {
                if x.is_empty() {
                    continue;
                }
                if is_skip {
                    out.push((x, "x".to_string()));
                } else {
                    let x_starts_eng = x.as_bytes()[0].is_ascii_alphanumeric();
                    for xx in x.chars() {
                        let tag = if xx == '.' || xx.is_ascii_digit() {
                            "m"
                        } else if x_starts_eng {
                            "eng"
                        } else {
                            "x"
                        };
                        out.push((xx.to_string(), tag.to_string()));
                    }
                }
            }
        }
    }
    out
}

fn jieba_cut_dag_plain(db: &G2pDb, sentence: &str) -> Vec<String> {
    let (chars, offs) = char_offsets(sentence);
    let n = chars.len();
    if n == 0 {
        return Vec::new();
    }
    let route = jieba_dag_and_route(db, &chars, &offs, sentence);
    let mut out = Vec::new();
    let mut x = 0usize;
    let mut buf = String::new();
    let flush = |buf: &mut String, out: &mut Vec<String>| {
        if buf.is_empty() {
            return;
        }
        let bchars: Vec<char> = buf.chars().collect();
        if bchars.len() == 1 {
            out.push(std::mem::take(buf));
        } else if db.jieba_get(buf).map(|(f, _)| f).unwrap_or(0) == 0 {
            out.extend(finalseg_cut(db, buf));
            buf.clear();
        } else {
            for ch in bchars {
                out.push(ch.to_string());
            }
            buf.clear();
        }
    };
    while x < n {
        let y = route[x].1 + 1;
        let lw = &sentence[offs[x]..offs[y]];
        if y - x == 1 {
            buf.push_str(lw);
        } else {
            flush(&mut buf, &mut out);
            out.push(lw.to_string());
        }
        x = y;
    }
    flush(&mut buf, &mut out);
    out
}

fn jieba_cut_for_search(db: &G2pDb, sentence: &str) -> Vec<String> {
    let mut top = Vec::new();
    for (blk, is_han) in split_by_pred(sentence, is_han_default_char) {
        if blk.is_empty() {
            continue;
        }
        if is_han {
            top.extend(jieba_cut_dag_plain(db, &blk));
        } else {
            for (x, is_skip) in split_skip_internal(&blk) {
                if x.is_empty() {
                    continue;
                }
                if is_skip {
                    top.push(x);
                } else {
                    for xx in x.chars() {
                        top.push(xx.to_string());
                    }
                }
            }
        }
    }
    let mut out = Vec::new();
    for w in top {
        let (wc, wo) = char_offsets(&w);
        if wc.len() > 2 {
            for i in 0..wc.len() - 1 {
                let g2 = &w[wo[i]..wo[i + 2]];
                if db.jieba_get(g2).map(|(f, _)| f).unwrap_or(0) > 0 {
                    out.push(g2.to_string());
                }
            }
        }
        if wc.len() > 3 {
            for i in 0..wc.len() - 2 {
                let g3 = &w[wo[i]..wo[i + 3]];
                if db.jieba_get(g3).map(|(f, _)| f).unwrap_or(0) > 0 {
                    out.push(g3.to_string());
                }
            }
        }
        out.push(w);
    }
    out
}

// ------------------------------------------------------------------ pypinyin port

fn simple_seg(s: &str) -> Vec<(String, bool)> {
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut cur_han = false;
    let mut first = true;
    for c in s.chars() {
        let h = is_hans_char(c);
        if first {
            cur_han = h;
            cur.push(c);
            first = false;
        } else if h == cur_han {
            cur.push(c);
        } else {
            out.push((std::mem::take(&mut cur), cur_han));
            cur_han = h;
            cur.push(c);
        }
    }
    if !first {
        out.push((cur, cur_han));
    }
    out
}

enum PhraseMatch {
    Db(Vec<u8>),
    Override(&'static [(&'static str, &'static str)]),
}

/// Forward longest-phrase match on `pinyin_phrases` + optional R8/B1 overrides (exact `mmseg.Seg.cut` port).
fn walk_phrase(
    db: &G2pDb,
    run: &str,
    offs: &[usize],
    pos: usize,
    reading_rev: bool,
    b1_on: bool,
) -> Option<(usize, PhraseMatch)> {
    let n = offs.len() - 1;
    let mut best: Option<(usize, PhraseMatch)> = None;
    let mut end = pos + 1;
    while end <= n {
        let frag = &run[offs[pos]..offs[end]];
        let ov_exact = if reading_rev || b1_on {
            b1::phrase_override(frag, reading_rev, b1_on)
        } else {
            None
        };
        let ov_longer = (reading_rev || b1_on) && b1::has_override_prefix(frag, reading_rev, b1_on);
        match db.pinyin_phrase_query(frag) {
            KvQuery::None => {
                if let Some(ov) = ov_exact {
                    best = Some((end, PhraseMatch::Override(ov)));
                }
                if !ov_longer {
                    break;
                }
                end += 1;
            }
            KvQuery::PrefixOnly => {
                if let Some(ov) = ov_exact {
                    best = Some((end, PhraseMatch::Override(ov)));
                }
                end += 1;
            }
            KvQuery::Exact { val, has_longer } => {
                if let Some(ov) = ov_exact {
                    best = Some((end, PhraseMatch::Override(ov)));
                } else {
                    best = Some((end, PhraseMatch::Db(val)));
                }
                if !has_longer && !ov_longer {
                    break;
                }
                end += 1;
            }
        }
    }
    best
}

fn lazy_pinyin_pair(db: &G2pDb, word: &str, reading_rev: bool, b1_on: bool) -> (Vec<String>, Vec<String>) {
    let mut initials = Vec::new();
    let mut finals = Vec::new();
    for (run, all_hans) in simple_seg(word) {
        if !all_hans {
            initials.push(run.clone());
            finals.push(run);
            continue;
        }
        let (chars, offs) = char_offsets(&run);
        let mut pos = 0usize;
        while pos < chars.len() {
            if let Some((end, pm)) = walk_phrase(db, &run, &offs, pos, reading_rev, b1_on) {
                match pm {
                    PhraseMatch::Db(val) => {
                        for (ini, fin) in db.decode_phrase_syllables(&val) {
                            initials.push(ini.to_string());
                            finals.push(fin.to_string());
                        }
                    }
                    PhraseMatch::Override(pairs) => {
                        for &(ini, fin) in pairs {
                            initials.push(ini.to_string());
                            finals.push(fin.to_string());
                        }
                    }
                }
                pos = end;
            } else {
                let ch = chars[pos];
                if reading_rev {
                    if let Some((ini, fin)) = b1::r8_single_char_override(ch) {
                        initials.push(ini.to_string());
                        finals.push(fin.to_string());
                        pos += 1;
                        continue;
                    }
                }
                if let Some((ini, fin)) = db.pinyin_char(ch) {
                    initials.push(ini.to_string());
                    finals.push(fin.to_string());
                } else {
                    let s = ch.to_string();
                    initials.push(s.clone());
                    finals.push(s);
                }
                pos += 1;
            }
        }
    }
    (initials, finals)
}

// ------------------------------------------------------------------ tone_sandhi port

fn split_word(db: &G2pDb, word: &str) -> (String, String) {
    let mut wl = jieba_cut_for_search(db, word);
    wl.sort_by_key(|s| s.chars().count()); // stable sort matching Python sorted(..., key=len)
    let first = &wl[0];
    let idx = word.find(first.as_str()).unwrap_or(0);
    if idx == 0 {
        (first.clone(), word[first.len()..].to_string())
    } else {
        (word[..word.len() - first.len()].to_string(), first.clone())
    }
}

fn all_tone_three(finals: &[String]) -> bool {
    finals.iter().all(|x| x.ends_with('3'))
}

fn sub_finals(db: &G2pDb, word: &str, reading_rev: bool, b1_on: bool) -> Vec<String> {
    let mut f = lazy_pinyin_pair(db, word, reading_rev, b1_on).1;
    for (i, ch) in word.chars().enumerate() {
        if ch == '嗯' && i < f.len() {
            f[i] = "n2".to_string();
        }
    }
    f
}

fn pre_merge_for_modify(
    db: &G2pDb,
    mut seg: Vec<(String, String)>,
    reading_rev: bool,
    b1_on: bool,
) -> Vec<(String, String)> {
    // 1. mergeBu
    {
        let mut out = Vec::with_capacity(seg.len());
        for i in 0..seg.len() {
            let (mut word, pos) = seg[i].clone();
            if pos != "x" && pos != "eng" && i > 0 && seg[i - 1].0 == "不" {
                word = format!("不{word}");
            }
            let next_pos = seg.get(i + 1).map(|x| x.1.as_str());
            if word != "不" || next_pos.is_none() || matches!(next_pos, Some("x" | "eng")) {
                out.push((word, pos));
            }
        }
        seg = out;
    }
    // 2. mergeYi
    {
        let mut nseg: Vec<(String, String)> = Vec::with_capacity(seg.len());
        let mut skip_next = false;
        for i in 0..seg.len() {
            if skip_next {
                skip_next = false;
                continue;
            }
            if i > 0
                && seg[i].0 == "一"
                && i + 1 < seg.len()
                && seg[i - 1].0 == seg[i + 1].0
                && seg[i - 1].1 == "v"
                && seg[i + 1].1 != "x"
                && seg[i + 1].1 != "eng"
            {
                let last = nseg.last_mut().unwrap();
                last.0 = format!("{}一{}", last.0, seg[i + 1].0);
                skip_next = true;
            } else {
                nseg.push(seg[i].clone());
            }
        }
        let mut out: Vec<(String, String)> = Vec::with_capacity(nseg.len());
        for (word, pos) in nseg {
            if let Some(last) = out.last_mut() {
                if last.0 == "一" && pos != "x" && pos != "eng" {
                    last.0.push_str(&word);
                    continue;
                }
            }
            out.push((word, pos));
        }
        seg = out;
    }
    // 3. mergeReduplication
    {
        let mut out: Vec<(String, String)> = Vec::with_capacity(seg.len());
        for (word, pos) in seg {
            if let Some(last) = out.last_mut() {
                if word == last.0 && pos != "x" && pos != "eng" {
                    last.0.push_str(&word);
                    continue;
                }
            }
            out.push((word, pos));
        }
        seg = out;
    }
    // 4. mergeContinuousThreeTones
    {
        let sub: Vec<Vec<String>> = seg
            .iter()
            .map(|(w, p)| {
                if p == "x" || p == "eng" {
                    vec!["0".to_string()]
                } else {
                    sub_finals(db, w, reading_rev, b1_on)
                }
            })
            .collect();
        let mut merge_last = vec![false; seg.len()];
        let mut out: Vec<(String, String)> = Vec::with_capacity(seg.len());
        for i in 0..seg.len() {
            let (word, pos) = &seg[i];
            if pos != "x"
                && pos != "eng"
                && i > 0
                && all_tone_three(&sub[i - 1])
                && all_tone_three(&sub[i])
                && !merge_last[i - 1]
            {
                let pchars: Vec<char> = seg[i - 1].0.chars().collect();
                let is_red = pchars.len() == 2 && pchars[0] == pchars[1];
                if !is_red && pchars.len() + word.chars().count() <= 3 {
                    out.last_mut().unwrap().0.push_str(word);
                    merge_last[i] = true;
                    continue;
                }
            }
            out.push((word.clone(), pos.clone()));
        }
        seg = out;
    }
    // 5. mergeContinuousThreeTones2
    {
        let sub: Vec<Vec<String>> = seg
            .iter()
            .map(|(w, p)| {
                if p == "x" || p == "eng" {
                    vec!["0".to_string()]
                } else {
                    sub_finals(db, w, reading_rev, b1_on)
                }
            })
            .collect();
        let mut merge_last = vec![false; seg.len()];
        let mut out: Vec<(String, String)> = Vec::with_capacity(seg.len());
        for i in 0..seg.len() {
            let (word, pos) = &seg[i];
            if pos != "x"
                && pos != "eng"
                && i > 0
                && sub[i - 1].last().map(|s| s.ends_with('3')).unwrap_or(false)
                && sub[i].first().map(|s| s.ends_with('3')).unwrap_or(false)
                && !merge_last[i - 1]
            {
                let pchars: Vec<char> = seg[i - 1].0.chars().collect();
                let is_red = pchars.len() == 2 && pchars[0] == pchars[1];
                if !is_red && pchars.len() + word.chars().count() <= 3 {
                    out.last_mut().unwrap().0.push_str(word);
                    merge_last[i] = true;
                    continue;
                }
            }
            out.push((word.clone(), pos.clone()));
        }
        seg = out;
    }
    // 6. mergeEr
    {
        let mut out: Vec<(String, String)> = Vec::with_capacity(seg.len());
        for (word, pos) in seg {
            if let Some(last) = out.last_mut() {
                if word == "儿" && last.1 != "x" && last.1 != "eng" {
                    last.0.push_str(&word);
                    continue;
                }
            }
            out.push((word, pos));
        }
        seg = out;
    }
    seg
}

fn modified_tone(db: &G2pDb, word: &str, pos: &str, mut finals: Vec<String>) -> Vec<String> {
    let cps: Vec<char> = word.chars().collect();
    // 1. buSandhi
    if cps.len() == 3 && cps[1] == '不' {
        if 1 < finals.len() {
            set_tone(&mut finals[1], '5');
        }
    } else {
        for i in 0..cps.len() {
            if cps[i] == '不' && i + 1 < cps.len() && i + 1 < finals.len() && finals[i + 1].ends_with('4') {
                set_tone(&mut finals[i], '2');
            }
        }
    }
    // 2. yiSandhi
    if !(cps.contains(&'一') && cps.iter().all(|&c| c == '一' || db.is_py_numeric(c))) {
        if cps.len() == 3 && cps[1] == '一' && cps[0] == cps[2] {
            if 1 < finals.len() {
                set_tone(&mut finals[1], '5');
            }
        } else if word.starts_with("第一") {
            if 1 < finals.len() {
                set_tone(&mut finals[1], '1');
            }
        } else {
            for i in 0..cps.len() {
                if cps[i] == '一' && i + 1 < cps.len() && i + 1 < finals.len() {
                    if finals[i + 1].ends_with('4') || finals[i + 1].ends_with('5') {
                        set_tone(&mut finals[i], '2');
                    } else if !is_sandhi_punc(cps[i + 1]) {
                        set_tone(&mut finals[i], '4');
                    }
                }
            }
        }
    }
    // 3. neuralSandhi
    if !is_must_not_neural(word) {
        let pos0 = pos.chars().next().unwrap_or('\0');
        for j in 1..cps.len() {
            if cps[j] == cps[j - 1] && matches!(pos0, 'n' | 'v' | 'a') && j < finals.len() {
                set_tone(&mut finals[j], '5');
            }
        }
        let ge_idx = cps.iter().position(|&c| c == '个');
        let last = *cps.last().unwrap_or(&'\0');
        let flen = finals.len();
        if !cps.is_empty() && "吧呢啊呐噻嘛吖嗨哦哒滴哩哟喽啰耶喔诶".contains(last) {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if !cps.is_empty() && "的地得".contains(last) {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if cps.len() == 1 && "了着过".contains(last) && matches!(pos, "ul" | "uz" | "ug") {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if cps.len() > 1 && "们子".contains(last) && matches!(pos, "r" | "n") {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if cps.len() > 1 && "上下".contains(last) && matches!(pos, "s" | "l" | "f") {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if cps.len() > 1 && "来去".contains(last) && "上下进出回过起开".contains(cps[cps.len() - 2]) {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        } else if ge_idx.map(|gi| gi >= 1 && (db.is_py_numeric(cps[gi - 1]) || "几有两半多各整每做是".contains(cps[gi - 1]))).unwrap_or(false)
            || word == "个"
        {
            if let Some(gi) = ge_idx {
                if gi < finals.len() { set_tone(&mut finals[gi], '5'); }
            }
        } else if is_must_neural(word) || is_must_neural(last_n_chars(word, 2)) {
            if flen > 0 { set_tone(&mut finals[flen - 1], '5'); }
        }

        let (w0, w1) = split_word(db, word);
        let l0 = w0.chars().count().min(finals.len());
        let mut f0 = finals[..l0].to_vec();
        let mut f1 = finals[l0..].to_vec();
        if !f0.is_empty() && (is_must_neural(&w0) || is_must_neural(last_n_chars(&w0, 2))) {
            let k = f0.len() - 1;
            set_tone(&mut f0[k], '5');
        }
        if !f1.is_empty() && (is_must_neural(&w1) || is_must_neural(last_n_chars(&w1, 2))) {
            let k = f1.len() - 1;
            set_tone(&mut f1[k], '5');
        }
        f0.extend(f1);
        finals = f0;
    }
    // 4. threeSandhi
    let n = cps.len();
    if n == 2 && all_tone_three(&finals) && !finals.is_empty() {
        set_tone(&mut finals[0], '2');
    } else if n == 3 && finals.len() == 3 {
        let (w0, _) = split_word(db, word);
        let w0_len = w0.chars().count();
        if all_tone_three(&finals) {
            if w0_len == 2 {
                set_tone(&mut finals[0], '2');
                set_tone(&mut finals[1], '2');
            } else if w0_len == 1 {
                set_tone(&mut finals[1], '2');
            }
        } else {
            let mut f0 = finals[..w0_len.min(3)].to_vec();
            let mut f1 = finals[w0_len.min(3)..].to_vec();
            if all_tone_three(&f0) && f0.len() == 2 {
                set_tone(&mut f0[0], '2');
            }
            if all_tone_three(&f1) && f1.len() == 2 {
                set_tone(&mut f1[0], '2');
            } else if !f1.is_empty()
                && !all_tone_three(&f1)
                && f1[0].ends_with('3')
                && f0.last().map(|s| s.ends_with('3')).unwrap_or(false)
            {
                let k = f0.len() - 1;
                set_tone(&mut f0[k], '2');
            }
            f0.extend(f1);
            finals = f0;
        }
    } else if n == 4 && finals.len() == 4 {
        if all_tone_three(&finals[0..2]) {
            set_tone(&mut finals[0], '2');
        }
        if all_tone_three(&finals[2..4]) {
            set_tone(&mut finals[2], '2');
        }
    }
    finals
}

fn merge_erhua(
    initials: Vec<String>,
    mut finals: Vec<String>,
    word: &str,
    pos: &str,
) -> (Vec<String>, Vec<String>) {
    let cps: Vec<char> = word.chars().collect();
    let flen = finals.len();
    if flen > 0 && flen == cps.len() && cps[flen - 1] == '儿' && finals[flen - 1] == "er1" {
        finals[flen - 1] = "er2".to_string();
    }
    if !MUST_ERHUA.contains(&word) && (is_not_erhua(word) || matches!(pos, "a" | "j" | "nr")) {
        return (initials, finals);
    }
    if finals.len() != cps.len() {
        return (initials, finals);
    }
    let mut ni = Vec::with_capacity(initials.len());
    let mut nf: Vec<String> = Vec::with_capacity(finals.len());
    for i in 0..finals.len() {
        if i + 1 == finals.len()
            && cps[i] == '儿'
            && (finals[i] == "er2" || finals[i] == "er5")
            && !is_not_erhua(last_n_chars(word, 2))
            && !nf.is_empty()
        {
            let prev = nf.last_mut().unwrap();
            let last_ch = prev.pop().unwrap_or('5');
            prev.push('R');
            prev.push(last_ch);
        } else {
            ni.push(initials[i].clone());
            nf.push(finals[i].clone());
        }
    }
    (ni, nf)
}

fn get_initials_finals(db: &G2pDb, word: &str, reading_rev: bool, b1_on: bool) -> (Vec<String>, Vec<String>) {
    let (initials, mut finals) = lazy_pinyin_pair(db, word, reading_rev, b1_on);
    for (i, ch) in word.chars().enumerate() {
        if ch == '嗯' && i < finals.len() {
            finals[i] = "n2".to_string();
        }
    }
    let len = initials.len().min(finals.len());
    let mut i2 = Vec::with_capacity(len);
    let mut f2 = Vec::with_capacity(len);
    for k in 0..len {
        let c = &initials[k];
        let mut v = finals[k].clone();
        if v.starts_with('i') && v.as_bytes().get(1).map(|b| b.is_ascii_digit()).unwrap_or(false) {
            if matches!(c.as_str(), "z" | "c" | "s") {
                v = format!("ii{}", &v[1..]);
            } else if matches!(c.as_str(), "zh" | "ch" | "sh" | "r") {
                v = format!("iii{}", &v[1..]);
            }
        }
        i2.push(c.clone());
        f2.push(v);
    }
    (i2, f2)
}

fn zh_frontend_call(db: &G2pDb, text: &str, reading_rev: bool, b1_on: bool) -> String {
    let mut seg = jieba_lcut(db, text);
    seg = pre_merge_for_modify(db, seg, reading_rev, b1_on);

    let mut tokens: Vec<ZhToken> = Vec::with_capacity(seg.len());
    for (word, mut pos) in seg {
        let cps: Vec<char> = word.chars().collect();
        if pos == "x" && !cps.is_empty() {
            let min_c = *cps.iter().min().unwrap();
            let max_c = *cps.iter().max().unwrap();
            if min_c >= '\u{4e00}' && max_c <= '\u{9FFF}' {
                pos = "X".to_string();
            }
        } else if pos != "x" && is_frontend_punc(&word) {
            pos = "x".to_string();
        }
        if pos == "x" || pos == "eng" {
            if !word.is_empty() && !cps.iter().all(|&c| is_py_space(c)) {
                let ph = if pos == "x" && is_frontend_punc(&word) {
                    Some(word.clone())
                } else {
                    None
                };
                tokens.push(ZhToken {
                    text: word,
                    tag: pos,
                    whitespace: String::new(),
                    phonemes: ph,
                    pre_finals: Vec::new(),
                });
            } else if let Some(last) = tokens.last_mut() {
                last.whitespace.push_str(&word);
            }
            continue;
        } else if let Some(last) = tokens.last_mut() {
            if last.tag != "x" && last.tag != "eng" && last.whitespace.is_empty() {
                last.whitespace.push('/');
            }
        }

        let (mut sub_i, mut sub_f) = get_initials_finals(db, &word, reading_rev, b1_on);
        let pre_finals = if b1_on { sub_f.clone() } else { Vec::new() };
        sub_f = modified_tone(db, &word, &pos, sub_f);
        (sub_i, sub_f) = merge_erhua(sub_i, sub_f, &word, &pos);

        let mut phones: Vec<&str> = Vec::new();
        for i in 0..sub_i.len().min(sub_f.len()) {
            let c = sub_i[i].as_str();
            let v = sub_f[i].as_str();
            if !c.is_empty() {
                phones.push(c);
            }
            if !v.is_empty() && (!is_frontend_punc(v) || v != c) {
                phones.push(v);
            }
        }
        let mut joined = phones.join("_").replace("_eR", "_er").replace('R', "_R");
        // Insert '_' before every ASCII digit: /(?=\d)/g -> "_"
        let mut with_dig = String::with_capacity(joined.len() + 8);
        for ch in joined.chars() {
            if ch.is_ascii_digit() {
                with_dig.push('_');
            }
            with_dig.push(ch);
        }
        joined = with_dig;
        let mut ph = String::new();
        for p in joined.split('_') {
            ph.push_str(zh_map(p).unwrap_or(UNK));
        }
        tokens.push(ZhToken {
            text: word,
            tag: pos,
            whitespace: String::new(),
            phonemes: Some(ph),
            pre_finals,
        });
    }

    if reading_rev && text.contains('为') {
        b1::apply_r8_post(&mut tokens);
    }
    if b1_on {
        b1::apply_b1_post(&mut tokens);
    }

    let mut result = String::new();
    for tk in tokens {
        result.push_str(tk.phonemes.as_deref().unwrap_or(UNK));
        result.push_str(&tk.whitespace);
    }
    result
}

/// Segment normalized Mandarin+English text by `([A-Za-z '\-]*[A-Za-z][A-Za-z '\-]*)|([^A-Za-z]+)`.
fn split_en_zh_segments(norm: &str) -> Vec<(bool, &str)> {
    let b = norm.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    let is_en_span_ch = |c: u8| c.is_ascii_alphabetic() || c == b' ' || c == b'\'' || c == b'-';
    while i < b.len() {
        // Check if starting at i matches an English span containing at least one ASCII letter
        let mut j = i;
        let mut has_alpha = false;
        while j < b.len() && is_en_span_ch(b[j]) {
            if b[j].is_ascii_alphabetic() {
                has_alpha = true;
            }
            j += 1;
        }
        if has_alpha {
            out.push((true, &norm[i..j]));
            i = j;
        } else {
            // Non-ASCII-alpha run
            let mut k = i;
            while k < b.len() && !b[k].is_ascii_alphabetic() {
                // Stop if we hit a space/'/- that leads into an ASCII letter!
                if b[k] == b' ' || b[k] == b'\'' || b[k] == b'-' {
                    let mut look = k;
                    let mut leads_alpha = false;
                    while look < b.len() && is_en_span_ch(b[look]) {
                        if b[look].is_ascii_alphabetic() {
                            leads_alpha = true;
                            break;
                        }
                        look += 1;
                    }
                    if leads_alpha && k > i {
                        break;
                    }
                }
                let ch = norm[k..].chars().next().unwrap();
                k += ch.len_utf8();
            }
            if k == i {
                // Edge: space/'/- right at i that didn't have alpha after it -> consume 1 char
                let ch = norm[i..].chars().next().unwrap();
                k = i + ch.len_utf8();
            }
            out.push((false, &norm[i..k]));
            i = k;
        }
    }
    out
}

/// Full Mandarin (+ code-switch) G2P pipeline with optional R8 / B1 reading layers.
pub fn phonemize_zh_opts<F: Fn(&str) -> String>(
    db: &G2pDb,
    text: &str,
    prenorm: bool,
    reading_rev: bool,
    b1_on: bool,
    en_callable: F,
) -> String {
    if py_strip(text).is_empty() {
        return String::new();
    }
    let mut norm = if prenorm {
        let s = normalize_text(text, "zh");
        // replace(/[^\S ]/g, " ")
        s.chars().map(|c| if is_py_space(c) && c != ' ' { ' ' } else { c }).collect()
    } else {
        text.to_string()
    };
    norm = cn2an_transform(&norm);
    norm = map_punctuation(&norm);

    let mut segments = Vec::new();
    for (is_en, seg) in split_en_zh_segments(&norm) {
        let s = py_strip(seg);
        if s.is_empty() {
            continue;
        }
        if is_en {
            segments.push(en_callable(s));
        } else {
            segments.push(zh_frontend_call(db, s, reading_rev, b1_on));
        }
    }
    segments.join(" ")
}

/// Full Mandarin (+ code-switch) G2P pipeline matching `scripts/paradee_zh.py` + `g2p.mjs` (default layers OFF).
pub fn phonemize_zh<F: Fn(&str) -> String>(db: &G2pDb, text: &str, prenorm: bool, en_callable: F) -> String {
    phonemize_zh_opts(db, text, prenorm, false, false, en_callable)
}
