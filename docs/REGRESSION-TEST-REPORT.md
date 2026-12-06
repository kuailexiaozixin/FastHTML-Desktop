# Regression Test Report — FastHTML-Desktop

回归测试验证"前面所有改动没有破坏原有功能"。基线 HEAD=`f6b39f9`，本地=远端一致、
工作区干净。回归维度 5 个，全部通过。

## 维度 1：全量 + 冷启动
- 清除所有 `__pycache__` / `.pytest_cache` 后全量测试通过（冷启动，无缓存依赖）。
- compileall 全过。

## 维度 2：顺序独立性
- 无 pytest-randomly（未下载安装）；用文件名打乱，**3 次随机顺序全量**均通过。
- 证明测试间无隐藏顺序依赖（尤其 module 缓存：api.api 等在多个测试里被清理）。

## 维度 3：多 Python 版本
本机只有 3.13 装了完整依赖；3.12/3.14 是干净解释器。未下载依赖（遵守非必要不下载）：
- **3.12 / 3.13 / 3.14**：`compileall src/ tests/` 全部通过（语法兼容 >=3.10 声明）。
- 3 个版本对纯 stdlib 模块（bridge / mcp_tools._paths / _http）导入均通过。
- 全量功能测试在 3.13（有依赖环境）跑。

## 维度 4：高风险改动区定向回归（13 项，见 tests/test_regression.py）
逐一 pin 住前几轮每个修复，防"改回去"：
1. register_api 类对象自动实例化且可调用（API 轮修复）
2. 模块+类包裹的可操作错误提示
3. Bridge.methods 只读视图
4. applicationUpdate 三个 RPC 已注册（PPX 轮）
5. mcp_tools 内置工具已注册进 MCP（审查轮 1）
6. build.py 接线 create_installer（审查轮 2）
7. CLI icon 子命令存在
8. server 层 ASGI：FastHTML UI + /api OpenAPI 共存
9. Application 委托 server 层
10. 脚手架模板为模块级 @api_method（联调轮）
11. README 无虚假 pip install + 明确未发布
12. README 示例命名空间正确、用 forge.call
13. 惰性公开 API 全部可解析

## 维度 5：端到端冒烟（真实安装）
- 真实 `pip install -e .`（非 dry-run）成功。
- **脱离源码目录**：`forge --version` → FastHTML-Desktop 0.1.0；`forge new` 生成项目成功；`forge dev --help` 可用。
- 全局导入 `fasthtml_desktop`：27 个公开 API、create_ui 可调用。

## 结论
5 个回归维度全部通过，13 项修复点逐一确认未回归，端到端冒烟可用。
未发现回归缺陷。新增 `tests/test_regression.py`（13 项）作为长期回归守卫。

已知构建警告（非缺陷）：`pip install -e .` 时 setuptools 提示旧式 `license = {text=...}`
分类器建议改用 PEP 639 SPDX 表达式。因当前写法已被 GitHub 正确识别为 AGPL-3.0，
且回归测试原则是"验证不破坏、不顺手改"，故不改动，记录备查。
