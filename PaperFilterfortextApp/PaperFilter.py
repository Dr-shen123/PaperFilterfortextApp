#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WOS文献筛选工具 - Streamlit移动端简化版
功能：从单个WOS纯文本文件中筛选匹配的记录，基于筛选文件中的UT标识

移动端优化：
- 每次只处理2个文件（1个WOS纯文本 + 1个筛选文件）
- 触摸友好的界面
- 实时进度显示
- 结果直接下载

作者：AI Assistant
日期：2024-01-20
版本：2.0 (Streamlit简化版)
"""

import os
import csv
import streamlit as st
import pandas as pd
from datetime import datetime
from collections import defaultdict
from io import BytesIO, StringIO
import time
import traceback

# 页面配置 - 移动端优化
st.set_page_config(
    page_title="WOS文献筛选工具",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# 自定义CSS样式
st.markdown("""
<style>
    /* 移动端优化样式 */
    @media (max-width: 768px) {
        .stButton > button {
            width: 100%;
            margin: 8px 0;
            padding: 14px;
            font-size: 16px;
        }
        .stFileUploader {
            width: 100%;
        }
        .block-container {
            padding-top: 1rem;
            padding-bottom: 1rem;
        }
        .stProgress > div > div > div {
            background-color: #4CAF50;
        }
    }
    
    /* 通用样式 */
    .big-title {
        text-align: center;
        color: #2c3e50;
        margin-bottom: 20px;
    }
    .card {
        background: white;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        margin: 15px 0;
    }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 15px;
        border-radius: 10px;
        margin: 10px 0;
    }
    .success-msg {
        background-color: #d4edda;
        color: #155724;
        padding: 15px;
        border-radius: 8px;
        border: 1px solid #c3e6cb;
        margin: 15px 0;
    }
    .info-msg {
        background-color: #d1ecf1;
        color: #0c5460;
        padding: 15px;
        border-radius: 8px;
        border: 1px solid #bee5eb;
        margin: 15px 0;
    }
    .warning-msg {
        background-color: #fff3cd;
        color: #856404;
        padding: 15px;
        border-radius: 8px;
        border: 1px solid #ffeaa7;
        margin: 15px 0;
    }
    .step-indicator {
        display: flex;
        justify-content: space-between;
        margin: 20px 0;
        position: relative;
    }
    .step {
        text-align: center;
        flex: 1;
        padding: 10px;
        position: relative;
    }
    .step-number {
        width: 40px;
        height: 40px;
        border-radius: 50%;
        background: #e0e0e0;
        color: #666;
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 0 auto 10px;
        font-weight: bold;
        font-size: 18px;
    }
    .step.active .step-number {
        background: #4CAF50;
        color: white;
    }
    .step.completed .step-number {
        background: #45a049;
        color: white;
    }
    .step-line {
        position: absolute;
        top: 20px;
        left: 50%;
        right: 50%;
        height: 2px;
        background: #e0e0e0;
        z-index: -1;
    }
</style>
""", unsafe_allow_html=True)

class WOSStreamlitFilter:
    """Streamlit版本的WOS文献筛选器"""
    
    def __init__(self):
        self.initialize_session_state()
    
    def initialize_session_state(self):
        """初始化会话状态"""
        # 文件相关
        if 'filter_file' not in st.session_state:
            st.session_state.filter_file = None
        if 'wos_file' not in st.session_state:
            st.session_state.wos_file = None
        
        # 处理状态
        if 'is_processing' not in st.session_state:
            st.session_state.is_processing = False
        if 'is_completed' not in st.session_state:
            st.session_state.is_completed = False
        
        # 统计信息
        if 'stats' not in st.session_state:
            st.session_state.stats = {
                'start_time': None,
                'end_time': None,
                'filtered_count': 0,      # 筛选文件中UT总数
                'total_records': 0,       # WOS文件中的记录总数
                'matched_records': 0,     # 匹配到的记录数
                'duplicate_count': 0,     # 重复记录数
                'final_records': 0,       # 最终输出记录数
                'journals': defaultdict(int),
                'years': defaultdict(int)
            }
        
        # 结果数据
        if 'output_data' not in st.session_state:
            st.session_state.output_data = None
        if 'report_text' not in st.session_state:
            st.session_state.report_text = None
    
    def extract_ut_from_filter_file(self, file_content):
        """从筛选文件中提取UT集合"""
        ut_set = set()
        
        try:
            # 尝试使用不同的编码读取
            content_str = file_content.getvalue().decode('utf-8-sig')
            lines = content_str.split('\n')
            
            # 检查文件是否为制表符分隔
            if lines:
                first_line = lines[0]
                if '\t' in first_line:
                    # 使用csv模块读取制表符分隔文件
                    reader = csv.DictReader(StringIO(content_str), delimiter='\t')
                    
                    # 查找UT字段
                    ut_field = None
                    possible_fields = ['UT', 'WOS', 'ID', 'Accession Number', 'Unique ID']
                    
                    if reader.fieldnames:
                        for field in possible_fields:
                            if field in reader.fieldnames:
                                ut_field = field
                                break
                    
                    if ut_field:
                        for row_num, row in enumerate(reader, 1):
                            if ut_field in row and row[ut_field]:
                                ut = row[ut_field].strip()
                                if ut:
                                    ut_set.add(ut)
                    else:
                        # 如果没有找到标准字段名，尝试第一列
                        for line in lines[1:]:
                            if line.strip():
                                parts = line.split('\t')
                                if parts:
                                    ut_set.add(parts[0].strip())
                else:
                    # 如果不是制表符分隔，可能是每行一个UT
                    for line in lines:
                        ut = line.strip()
                        if ut and not line.startswith('#'):  # 跳过注释行
                            ut_set.add(ut)
            
            return ut_set, None
            
        except Exception as e:
            return None, f"读取筛选文件时出错: {str(e)}"
    
    def process_wos_file(self, file_content, ut_set):
        """处理WOS纯文本文件"""
        stats = {
            'total_records': 0,
            'matched_records': 0,
            'duplicate_count': 0,
            'journals': defaultdict(int),
            'years': defaultdict(int)
        }
        
        # 用于去重的UT集合
        seen_ut = set()
        
        # 用于存储匹配的记录
        matched_records = []
        
        try:
            # 读取文件内容
            content = file_content.getvalue().decode('utf-8', errors='ignore')
            lines = content.split('\n')
            
            current_record = []
            in_record = False
            
            # 进度条
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            total_lines = len(lines)
            processed_lines = 0
            
            for line in lines:
                processed_lines += 1
                
                # 更新进度（每100行更新一次）
                if processed_lines % 100 == 0 or processed_lines == total_lines:
                    progress = processed_lines / total_lines
                    progress_bar.progress(min(progress, 1.0))
                    status_text.info(f"处理进度: {processed_lines}/{total_lines} 行")
                
                line_stripped = line.rstrip('\n')
                
                # 跳过文件头（只处理记录部分）
                if not in_record and not line_stripped.startswith('PT '):
                    continue
                
                # 遇到PT，开始新记录
                if line_stripped.startswith('PT '):
                    # 处理上一条记录
                    if current_record:
                        self._process_record(current_record, ut_set, seen_ut, stats, matched_records)
                    
                    # 开始新记录
                    current_record = [line_stripped]
                    in_record = True
                    
                elif in_record:
                    # 继续收集当前记录
                    current_record.append(line_stripped)
                    
                    # 检查是否到达记录结尾
                    if line_stripped.startswith('ER'):
                        in_record = False
            
            # 处理最后一条记录
            if current_record:
                self._process_record(current_record, ut_set, seen_ut, stats, matched_records)
            
            # 完成进度条
            progress_bar.progress(1.0)
            status_text.empty()
            
            return matched_records, stats, None
            
        except Exception as e:
            return None, None, f"处理WOS文件时出错: {str(e)}"
    
    def _process_record(self, record, ut_set, seen_ut, stats, matched_records):
        """处理单条记录"""
        stats['total_records'] += 1
        
        # 提取UT
        ut = None
        journal = 'Unknown'
        year = 'Unknown'
        
        for line in record:
            if line.startswith('UT '):
                ut = line[3:].strip()
            elif line.startswith('SO '):
                journal = line[3:].strip()
            elif line.startswith('PY '):
                year = line[3:].strip()
        
        if not ut:
            return
        
        # 检查是否匹配
        if ut in ut_set:
            # 检查是否重复
            if ut in seen_ut:
                stats['duplicate_count'] += 1
                return
            
            # 记录该UT已处理（去重）
            seen_ut.add(ut)
            
            # 更新统计信息
            stats['matched_records'] += 1
            stats['journals'][journal] += 1
            stats['years'][year] += 1
            
            # 添加到匹配记录列表
            matched_records.append('\n'.join(record))
    
    def generate_output_file(self, matched_records):
        """生成输出文件内容"""
        # WOS标准文件头
        output_lines = [
            "FN Clarivate Analytics Web of Science",
            "VR 1.0",
            ""
        ]
        
        # 添加所有匹配的记录
        for i, record in enumerate(matched_records):
            if i > 0:
                output_lines.append("")  # 记录间空行
            output_lines.append(record)
        
        # 文件结尾
        output_lines.append("")
        output_lines.append("EF")
        
        return '\n'.join(output_lines)
    
    def generate_report(self):
        """生成处理报告"""
        stats = st.session_state.stats
        
        # 计算处理时间
        duration = ""
        if stats['start_time'] and stats['end_time']:
            duration_seconds = (stats['end_time'] - stats['start_time']).total_seconds()
            if duration_seconds < 60:
                duration = f"{duration_seconds:.1f}秒"
            else:
                duration = f"{duration_seconds/60:.1f}分钟"
        
        # 计算匹配率
        match_rate = 0
        if stats['filtered_count'] > 0:
            match_rate = (stats['final_records'] / stats['filtered_count']) * 100
        
        # 构建报告
        report_lines = [
            "=" * 60,
            "WOS文献筛选处理报告",
            "=" * 60,
            f"处理时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"处理时长: {duration}",
            "",
            "=" * 60,
            "处理统计",
            "=" * 60,
            f"筛选列表文献数: {stats['filtered_count']:,}",
            f"WOS文件记录总数: {stats['total_records']:,}",
            f"匹配记录数: {stats['matched_records']:,}",
            f"重复记录数: {stats['duplicate_count']:,}",
            f"最终输出记录数: {stats['final_records']:,}",
            f"匹配成功率: {match_rate:.2f}%",
            ""
        ]
        
        # 添加期刊分布（Top 5）
        if stats['journals']:
            report_lines.extend([
                "=" * 60,
                "期刊分布 (Top 5)",
                "=" * 60,
            ])
            
            sorted_journals = sorted(stats['journals'].items(), key=lambda x: x[1], reverse=True)[:5]
            for journal, count in sorted_journals:
                if journal != 'Unknown':
                    report_lines.append(f"{journal}: {count:,}篇")
            
            report_lines.append("")
        
        # 添加年份分布
        if stats['years']:
            report_lines.extend([
                "=" * 60,
                "年份分布",
                "=" * 60,
            ])
            
            sorted_years = sorted(stats['years'].items(), key=lambda x: x[0])
            for year, count in sorted_years:
                if year != 'Unknown':
                    report_lines.append(f"{year}: {count:,}篇")
        
        report_lines.extend([
            "",
            "=" * 60,
            "处理状态",
            "=" * 60,
            "✓ 筛选处理完成",
            "✓ 输出文件已生成",
            "✓ 已进行去重处理",
            "=" * 60,
        ])
        
        return '\n'.join(report_lines)
    
    def render_ui(self):
        """渲染用户界面"""
        
        # 标题
        st.markdown("<h1 class='big-title'>📚 WOS文献筛选工具</h1>", unsafe_allow_html=True)
        st.markdown("<p style='text-align: center; color: #7f8c8d;'>移动端简化版 | 每次处理2个文件</p>", unsafe_allow_html=True)
        
        # 步骤指示器
        col1, col2, col3 = st.columns(3)
        with col1:
            step_class = "step active" if not st.session_state.is_processing else "step completed"
            st.markdown(f"""
            <div class="{step_class}">
                <div class="step-number">1</div>
                <div>上传文件</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col2:
            step_class = "step active" if st.session_state.is_processing else "step"
            step_class = "step completed" if st.session_state.is_completed else step_class
            st.markdown(f"""
            <div class="{step_class}">
                <div class="step-number">2</div>
                <div>处理筛选</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col3:
            step_class = "step active" if st.session_state.is_completed else "step"
            st.markdown(f"""
            <div class="{step_class}">
                <div class="step-number">3</div>
                <div>下载结果</div>
            </div>
            """, unsafe_allow_html=True)
        
        st.markdown("<div class='step-line'></div>", unsafe_allow_html=True)
        
        # 主内容区域
        tab1, tab2, tab3 = st.tabs(["📁 文件上传", "⚙️ 开始处理", "📊 结果与报告"])
        
        with tab1:
            self.render_upload_tab()
        
        with tab2:
            self.render_processing_tab()
        
        with tab3:
            self.render_results_tab()
        
        # 页脚
        st.markdown("---")
        st.markdown(
            """
            <div style='text-align: center; color: #7f8c8d; font-size: 0.9em;'>
            <p>📚 WOS文献筛选工具 - 移动端简化版 | 每次处理2个文件</p>
            <p>功能：基于UT标识从WOS文件中筛选匹配的文献记录</p>
            </div>
            """,
            unsafe_allow_html=True
        )
    
    def render_upload_tab(self):
        """渲染文件上传标签页"""
        st.markdown("""
        <div class='info-msg'>
        <strong>📋 使用说明：</strong><br>
        1. 筛选文件：制表符分隔的文本文件，包含UT（WOS唯一标识符）列<br>
        2. WOS文件：从Web of Science导出的纯文本格式文献文件<br>
        3. 程序将筛选出UT匹配的记录并生成结果文件
        </div>
        """, unsafe_allow_html=True)
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("#### 📄 筛选文件")
            st.markdown("""
            **要求：**
            - 制表符分隔的文本文件 (.txt)
            - 包含UT（WOS唯一标识符）列
            - 文件大小建议小于10MB
            
            **常见格式：**
            ```
            UT\t标题\t作者\t期刊
            WOS:000123\t...\t...\t...
            ```
            """)
            
            filter_file = st.file_uploader(
                "上传筛选文件",
                type=['txt', 'csv'],
                key="filter_uploader",
                help="选择制表符分隔的筛选文件"
            )
            
            if filter_file is not None:
                st.session_state.filter_file = filter_file
                file_size = filter_file.size / 1024 / 1024
                st.success(f"✅ 已上传筛选文件: {filter_file.name} ({file_size:.2f} MB)")
                
                # 显示文件预览
                with st.expander("👀 文件预览（前5行）"):
                    try:
                        content = filter_file.getvalue().decode('utf-8-sig')
                        lines = content.split('\n')[:5]
                        st.code('\n'.join(lines))
                    except:
                        st.warning("无法预览文件内容")
        
        with col2:
            st.markdown("#### 📑 WOS纯文本文件")
            st.markdown("""
            **要求：**
            - 从Web of Science导出的纯文本格式
            - 标准WOS格式，以"FN Clarivate Analytics"开头
            - 每条记录以"PT "开始，"ER"结束
            
            **示例格式：**
            ```
            FN Clarivate Analytics Web of Science
            VR 1.0
            PT J
            UT WOS:000123456700001
            ...
            ER
            ```
            """)
            
            wos_file = st.file_uploader(
                "上传WOS文件",
                type=['txt'],
                key="wos_uploader",
                help="选择WOS纯文本格式文件"
            )
            
            if wos_file is not None:
                st.session_state.wos_file = wos_file
                file_size = wos_file.size / 1024 / 1024
                st.success(f"✅ 已上传WOS文件: {wos_file.name} ({file_size:.2f} MB)")
                
                # 检查文件格式
                try:
                    content = wos_file.getvalue().decode('utf-8', errors='ignore')
                    if 'FN Clarivate' in content[:100]:
                        st.info("✓ 检测到标准WOS文件格式")
                    else:
                        st.warning("⚠️ 文件可能不是标准WOS格式，但仍可尝试处理")
                    
                    # 显示文件头
                    with st.expander("👀 文件头部预览"):
                        st.code(content[:500])
                except:
                    pass
        
        # 文件验证
        if st.session_state.filter_file and st.session_state.wos_file:
            st.markdown("""
            <div class='success-msg'>
            ✅ 文件准备就绪，请切换到"开始处理"标签页
            </div>
            """, unsafe_allow_html=True)
    
    def render_processing_tab(self):
        """渲染处理标签页"""
        st.markdown("### ⚙️ 开始处理")
        
        # 检查文件是否上传
        if not st.session_state.filter_file or not st.session_state.wos_file:
            st.warning("请先上传两个文件")
            return
        
        # 显示文件信息
        col1, col2 = st.columns(2)
        with col1:
            st.info(f"筛选文件: {st.session_state.filter_file.name}")
        with col2:
            st.info(f"WOS文件: {st.session_state.wos_file.name}")
        
        # 开始处理按钮
        if st.button("▶️ 开始筛选处理", type="primary", use_container_width=True):
            with st.spinner("正在处理..."):
                try:
                    # 重置状态
                    st.session_state.is_processing = True
                    st.session_state.is_completed = False
                    
                    # 记录开始时间
                    st.session_state.stats['start_time'] = datetime.now()
                    
                    # 步骤1: 提取筛选文件中的UT
                    st.info("步骤1: 读取筛选文件...")
                    ut_set, error = self.extract_ut_from_filter_file(st.session_state.filter_file)
                    
                    if error:
                        st.error(error)
                        return
                    
                    if not ut_set:
                        st.error("筛选文件中未找到有效的UT标识")
                        return
                    
                    st.success(f"找到 {len(ut_set):,} 个UT标识")
                    st.session_state.stats['filtered_count'] = len(ut_set)
                    
                    # 步骤2: 处理WOS文件
                    st.info("步骤2: 筛选WOS文件...")
                    matched_records, file_stats, error = self.process_wos_file(
                        st.session_state.wos_file, ut_set
                    )
                    
                    if error:
                        st.error(error)
                        return
                    
                    # 更新统计信息
                    st.session_state.stats.update(file_stats)
                    st.session_state.stats['final_records'] = len(matched_records)
                    st.session_state.stats['end_time'] = datetime.now()
                    
                    # 步骤3: 生成输出文件
                    st.info("步骤3: 生成结果文件...")
                    output_content = self.generate_output_file(matched_records)
                    
                    # 保存到session state
                    st.session_state.output_data = output_content.encode('utf-8')
                    
                    # 步骤4: 生成报告
                    st.session_state.report_text = self.generate_report()
                    
                    # 标记完成
                    st.session_state.is_processing = False
                    st.session_state.is_completed = True
                    
                    # 显示完成消息
                    st.success("✅ 处理完成！")
                    st.balloons()
                    
                except Exception as e:
                    st.error(f"处理过程中出错: {str(e)}")
                    st.code(traceback.format_exc())
        
        # 显示当前状态
        if st.session_state.is_processing:
            st.warning("🔄 处理进行中，请勿关闭页面...")
        
        # 显示统计信息（如果已有）
        if st.session_state.stats['total_records'] > 0:
            st.markdown("#### 📊 当前统计")
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("总记录数", f"{st.session_state.stats['total_records']:,}")
            with col2:
                st.metric("匹配记录", f"{st.session_state.stats['matched_records']:,}")
            with col3:
                st.metric("重复记录", f"{st.session_state.stats['duplicate_count']:,}")
            
            col4, col5 = st.columns(2)
            with col4:
                if st.session_state.stats['filtered_count'] > 0:
                    match_rate = (st.session_state.stats['final_records'] / 
                                 st.session_state.stats['filtered_count'] * 100)
                    st.metric("匹配率", f"{match_rate:.1f}%")
            with col5:
                if st.session_state.stats['start_time'] and st.session_state.stats['end_time']:
                    duration = (st.session_state.stats['end_time'] - 
                               st.session_state.stats['start_time']).total_seconds()
                    st.metric("处理时间", f"{duration:.1f}秒")
    
    def render_results_tab(self):
        """渲染结果标签页"""
        st.markdown("### 📊 结果与报告")
        
        if not st.session_state.is_completed or st.session_state.output_data is None:
            st.info("请先完成文件处理")
            return
        
        # 显示统计摘要
        stats = st.session_state.stats
        st.markdown(f"""
        <div class='stat-card'>
            <h3 style='color: white; margin-top: 0;'>筛选结果摘要</h3>
            <div style='display: flex; justify-content: space-between;'>
                <div>
                    <div style='font-size: 24px; font-weight: bold;'>{stats['final_records']:,}</div>
                    <div>输出记录</div>
                </div>
                <div>
                    <div style='font-size: 24px; font-weight: bold;'>{stats['filtered_count']:,}</div>
                    <div>筛选目标</div>
                </div>
                <div>
                    <div style='font-size: 24px; font-weight: bold;'>
                        {(stats['final_records']/stats['filtered_count']*100):.1f}%
                    </div>
                    <div>匹配率</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        # 下载结果文件
        st.markdown("#### 📥 下载结果文件")
        
        # 生成下载文件名
        original_name = st.session_state.wos_file.name
        name_without_ext = os.path.splitext(original_name)[0]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        download_filename = f"{name_without_ext}_筛选结果_{timestamp}.txt"
        
        st.download_button(
            label="📥 下载筛选结果文件",
            data=st.session_state.output_data,
            file_name=download_filename,
            mime="text/plain",
            use_container_width=True
        )
        
        # 显示报告
        st.markdown("#### 📋 详细处理报告")
        
        with st.expander("查看完整报告", expanded=True):
            st.text(st.session_state.report_text)
        
        # 结果预览
        st.markdown("#### 👀 结果预览")
        
        col1, col2 = st.columns(2)
        
        with col1:
            with st.expander("前3条匹配记录"):
                content = st.session_state.output_data.decode('utf-8')
                records = content.split('\nER\n')
                preview = '\nER\n'.join(records[:3]) + ('\nER' if len(records) >= 3 else '')
                st.code(preview[:2000])
        
        with col2:
            with st.expander("期刊分布（Top 5）"):
                if stats['journals']:
                    sorted_journals = sorted(stats['journals'].items(), 
                                           key=lambda x: x[1], reverse=True)[:5]
                    
                    journal_data = []
                    for journal, count in sorted_journals:
                        if journal != 'Unknown':
                            journal_data.append({"期刊": journal, "篇数": count})
                    
                    if journal_data:
                        df_journals = pd.DataFrame(journal_data)
                        st.dataframe(df_journals, use_container_width=True)
                    else:
                        st.info("无期刊信息")
        
        # 清理按钮
        if st.button("🔄 开始新的筛选", type="secondary", use_container_width=True):
            st.session_state.filter_file = None
            st.session_state.wos_file = None
            st.session_state.is_processing = False
            st.session_state.is_completed = False
            st.session_state.output_data = None
            st.session_state.report_text = None
            st.session_state.stats = {
                'start_time': None,
                'end_time': None,
                'filtered_count': 0,
                'total_records': 0,
                'matched_records': 0,
                'duplicate_count': 0,
                'final_records': 0,
                'journals': defaultdict(int),
                'years': defaultdict(int)
            }
            st.rerun()

def main():
    """主函数"""
    try:
        # 创建并运行应用
        wos_filter = WOSStreamlitFilter()
        wos_filter.render_ui()
        
    except Exception as e:
        st.error(f"程序运行出错: {str(e)}")
        st.code(traceback.format_exc())

if __name__ == "__main__":
    main()