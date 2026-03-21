# 产业链知识图谱

这是整个系统最有价值的资产——你的产业链认知的结构化沉淀。

## 格式说明

每个 YAML 文件代表一个产业链领域，包含多个技术趋势及其受益方。

```yaml
domain: "领域名称"
description: "领域描述"

trends:
  - name: "技术趋势名称"
    description: "趋势描述和投资逻辑"
    signals:          # CC 用这些关键词在 arXiv/GitHub 中匹配
      - "keyword1"
      - "keyword2"
    stage: "early | growing | mature"   # 趋势所处阶段
    chain:
      - role: "产业链环节"
        companies:
          - name: "公司名"
            ticker: "XXXX.XX"    # 股票代码 (可选)
            market: "US|CN|TW|KR|JP|EU"
            note: "补充说明"     # 可选
```

## 文件列表

| 文件 | 覆盖范围 |
|------|---------|
| ai_compute.yaml | AI 算力：GPU/HBM/封装/CoWoS |
| ai_networking.yaml | AI 网络：光模块/交换芯片/CPO |
| ai_software.yaml | AI 软件栈：框架/云服务/推理引擎 |
| semiconductor.yaml | 半导体设备/材料/EDA/制造 |

## 维护指南

1. **CC 发现新趋势时** → 你判断产业链受益方 → 添加到对应 YAML
2. **市场验证后** → 修正 stage、添加/移除公司
3. **定期回顾** → git log 查看你认知的演进
4. **保持精简** → 只写你真正理解的，不确定的加 `note: "待验证"`
