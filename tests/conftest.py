"""
pytest 全局配置。

- asyncio_mode = auto: 自动检测异步测试函数，无需显式装饰 @pytest.mark.asyncio
- 自定义 markers: slow / integration
"""

import pytest


pytest_plugins = []


def pytest_configure(config):
    """
    pytest 启动时回调。

    配置 asyncio 自动模式，以及自定义 markers。
    注意：asyncio_mode 通过 inicfg 设置，因为 addinivalue_line 只处理列表类配置项。
    """
    # 启用 asyncio auto 模式：自动检测 async def 测试函数
    config.inicfg["asyncio_mode"] = "auto"

    # 注册自定义 markers（markers 是列表类配置项，用 addinivalue_line 追加）
    config.addinivalue_line(
        "markers",
        "slow: 标记耗时较长的测试（集成测试、LLM 调用等）",
    )
    config.addinivalue_line(
        "markers",
        "integration: 标记需要 PostgreSQL/Redis 等外部依赖的集成测试",
    )
