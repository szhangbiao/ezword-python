# ezword-python Agent 协作指南

欢迎来到 `ezword-python` 项目！本文件定义了 AI 助手在协助开发本仓库时的核心规范与上下文。

## 项目概述
- **项目名称**：ezword-python
- **核心功能**：采集、清洗、整合英语词典数据、短语及例句，支持儿童英语与成人英语学习产品。
- **技术栈**：Python（数据采集、清洗、入库）、SQLite（本地存储）、Next.js + TypeScript（前端/应用层）。

## 开发与代码规范
1. **Python 脚本**：
   - 保持代码简洁、模块化，使用类型注解（Type Hints）。
   - 数据解析和入库操作需具备异常处理和日志记录。
2. **数据架构设计**：
   - 第一阶段重点关注单词基础表（`words`）。
   - 必须为后续的短语/句子扩展（`sentences` 和关联表）预留结构兼容性。
3. **工具与命令**：
   - 严禁使用 shell 命令直接修改或读取文件（必须使用专用工具如 `write_file`、`replace_file_content`、`read_file` 等）。
