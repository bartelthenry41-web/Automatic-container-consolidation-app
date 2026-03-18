import streamlit as st
import pandas as pd
import copy
import uuid

# ==========================================
# 核心拼箱算法逻辑
# ==========================================

def get_optimal_container(l_count: int, nl_count: int) -> int:
    total = l_count + nl_count
    if total <= 10:
        if l_count <= 10: return 10
        return 23
    if total <= 20:
        if l_count <= 10: return 20
        return 23
    if total <= 23:
        return 23
    return 46

def get_best_subset(chunks, target):
    best_sum = -1
    best_indices = []

    def dfs(index, current_sum, current_indices):
        nonlocal best_sum, best_indices
        if current_sum > target:
            return
        if current_sum > best_sum:
            best_sum = current_sum
            best_indices = list(current_indices)
        if best_sum == target:
            return

        for i in range(index, len(chunks)):
            current_indices.append(i)
            dfs(i + 1, current_sum + chunks[i]['quantity'], current_indices)
            current_indices.pop()
            if best_sum == target:
                return

    dfs(0, 0, [])
    return best_sum, best_indices

def fill_space_optimized(chunks, space, container):
    if space <= 0 or not chunks:
        return 0

    best_sum, indices = get_best_subset(chunks, space)
    
    sorted_indices = sorted(indices, reverse=True)
    for idx in sorted_indices:
        chunk = chunks[idx]
        for _ in range(chunk['quantity']):
            # 修复：将 chunk['orderId'] 改为 chunk['id']
            container.append({'orderId': chunk['id'], 'sku': chunk['sku'], 'type': chunk['type']})
        chunks.pop(idx)

    space -= best_sum

    if space > 0 and chunks:
        chunks.sort(key=lambda x: x['quantity'], reverse=True)
        chunk = chunks[0]
        take = min(space, chunk['quantity'])
        for _ in range(take):
            # 修复：将 chunk['orderId'] 改为 chunk['id']
            container.append({'orderId': chunk['id'], 'sku': chunk['sku'], 'type': chunk['type']})
        chunk['quantity'] -= take
        space -= take
        if chunk['quantity'] == 0:
            chunks.pop(0)

    return space

def generate_process_log(orders, containers):
    log = []
    order_distribution = {}
    
    for c in containers:
        all_items = c['l'] + c['nl']
        counts = {}
        for item in all_items:
            counts[item['orderId']] = counts.get(item['orderId'], 0) + 1
            
        for order_id, count in counts.items():
            if order_id not in order_distribution:
                order_distribution[order_id] = []
            order_distribution[order_id].append({'containerId': c['id'], 'count': count})
            
    for order in orders:
        dist = order_distribution.get(order['id'])
        if not dist: continue
        if len(dist) > 1:
            parts = "，".join([f"{d['count']}托装入集装箱 #{d['containerId']}" for d in dist])
            log.append(f"订单 {order['sku']} ({order['quantity']}托) 被拆分: {parts}。")
        else:
            log.append(f"订单 {order['sku']} ({order['quantity']}托) 全部装入集装箱 #{dist[0]['containerId']}。")
            
    for c in containers:
        all_items = c['l'] + c['nl']
        counts = {}
        for item in all_items:
            counts[item['sku']] = counts.get(item['sku'], 0) + 1
            
        skus = list(counts.keys())
        if len(skus) > 1:
            parts = " 和 ".join([f"{sku} ({counts[sku]}托)" for sku in skus])
            log.append(f"集装箱 #{c['id']} 进行了拼箱: 包含 {parts}。")
            
    return log

def pack_orders(orders):
    l_chunks = [copy.deepcopy(o) for o in orders if o['type'] == 'L']
    nl_chunks = [copy.deepcopy(o) for o in orders if o['type'] != 'L']

    l_chunks.sort(key=lambda x: x['quantity'], reverse=True)
    nl_chunks.sort(key=lambda x: x['quantity'], reverse=True)

    containers = []
    container_id = 1

    while l_chunks or nl_chunks:
        container_l = []
        container_nl = []
        l_space = 23
        total_space = 46

        l_space = fill_space_optimized(l_chunks, l_space, container_l)
        total_space -= len(container_l)

        total_space = fill_space_optimized(nl_chunks, total_space, container_nl)

        size = get_optimal_container(len(container_l), len(container_nl))
        containers.append({
            'id': container_id,
            'size': size,
            'l': container_l,
            'nl': container_nl
        })
        container_id += 1

    process_log = generate_process_log(orders, containers)
    return containers, process_log


# ==========================================
# Streamlit 前端界面
# ==========================================

st.set_page_config(page_title="智能拼箱计算器", page_icon="📦", layout="wide")

# 初始化 Session State
if 'orders' not in st.session_state:
    st.session_state.orders = []

st.title("📦 智能拼箱计算器")
st.markdown("根据装载规则自动拆分与合并订单，优化集装箱使用率。")

# 左右分栏布局
col1, col2 = st.columns([1, 2])

with col1:
    st.header("1. 添加订单")
    with st.form("add_order_form", clear_on_submit=True):
        sku = st.text_input("SKU / 订单号", placeholder="例如: SKU001")
        box_type = st.selectbox("套箱类型", options=['L', 'M', 'S'], format_func=lambda x: {
            'L': '大套箱 (不可双层堆垛)',
            'M': '中套箱 (可双层堆垛)',
            'S': '小套箱 (可双层堆垛)'
        }[x])
        quantity = st.number_input("托数", min_value=1, step=1)
        
        submitted = st.form_submit_button("添加至列表")
        if submitted:
            if not sku:
                st.error("请输入 SKU！")
            elif len(st.session_state.orders) >= 10:
                st.error("最多只能输入10个订单！")
            else:
                st.session_state.orders.append({
                    'id': str(uuid.uuid4()),
                    'sku': sku,
                    'type': box_type,
                    'quantity': quantity
                })
                st.success(f"已添加 {sku}")

    st.subheader(f"当前订单 ({len(st.session_state.orders)}/10)")
    if st.session_state.orders:
        df = pd.DataFrame(st.session_state.orders)
        df['类型'] = df['type'].map({'L': '大套箱', 'M': '中套箱', 'S': '小套箱'})
        st.dataframe(df[['sku', '类型', 'quantity']].rename(columns={'sku': 'SKU', 'quantity': '托数'}), use_container_width=True)
    else:
        st.info("暂无订单，请在上方添加")

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        calculate_btn = st.button("🚀 开始计算拼箱", type="primary", use_container_width=True, disabled=len(st.session_state.orders)==0)
    with col_btn2:
        if st.button("🗑️ 清空全部数据", use_container_width=True):
            st.session_state.orders = []
            st.rerun()

    with st.expander("ℹ️ 查看装载与拆分规则", expanded=False):
        st.markdown("""
        - **23规格集装箱**：双层堆垛最多装载46托（每层23托）。单层最多23托。
        - **10规格集装箱**：双层堆垛最多装载20托（每层10托）。单层最多10托。
        - **堆垛限制**：大套箱不可双层堆垛。包含大套箱的集装箱，其大套箱数量不能超过单层容量。
        - **双层堆垛条件**：23规格使用双层堆垛时，总数必须大于23；10规格使用双层堆垛时，总数必须大于10。
        - **拆分策略**：优先将同一个订单放在一个集装箱内。系统会自动寻找最优组合以填满集装箱。
        """)

with col2:
    st.header("2. 计算结果")
    if calculate_btn and st.session_state.orders:
        containers, process_log = pack_orders(st.session_state.orders)
        
        total_pallets = sum(o['quantity'] for o in st.session_state.orders)
        double_stacked_count = sum(1 for c in containers if c['size'] in [46, 20])
        double_stack_ratio = int((double_stacked_count / len(containers)) * 100) if containers else 0

        # 指标展示
        m1, m2, m3 = st.columns(3)
        m1.metric("总托数", f"{total_pallets} 托")
        m2.metric("所需集装箱", f"{len(containers)} 个")
        m3.metric("双层堆垛比例", f"{double_stack_ratio}%")

        st.divider()

        # 集装箱详情
        st.subheader("📦 集装箱分配详情")
        for i, c in enumerate(containers):
            total_items = len(c['l']) + len(c['nl'])
            is_double = c['size'] in [46, 20]
            stack_status = "双层堆垛" if is_double else "单层堆垛"
            
            with st.expander(f"集装箱 #{i+1} | {c['size']}托规格 | {stack_status} ({total_items}/{c['size']})", expanded=True):
                # 统计 SKU
                sku_counts = {}
                for item in c['l'] + c['nl']:
                    key = (item['sku'], item['type'])
                    sku_counts[key] = sku_counts.get(key, 0) + 1
                
                for (sku, btype), count in sku_counts.items():
                    type_name = {'L': '大套箱', 'M': '中套箱', 'S': '小套箱'}[btype]
                    st.write(f"- **{sku}**: {count} 托 ({type_name})")

        st.divider()

        # 拆分与拼箱日志
        st.subheader("📝 拆分与拼箱日志")
        if process_log:
            for log in process_log:
                st.text(log)
        else:
            st.write("没有发生拆分或拼箱。")
    elif not st.session_state.orders:
        st.info("请先在左侧添加订单，然后点击“开始计算拼箱”。")
