class AppError(Exception):
    """自定义异常基类"""
    code: str = 'INTERNAL_ERROR'
    message: str = '内部错误'

    def __init__(self, message: str = None, code: str = None):
        super().__init__(message)
        self.message = message or self.message
        self.code = code or self.code


class NotFound(AppError):
    """未找到资源"""
    code = 'NOT_FOUND'
    message = '未找到资源'


class ConfigError(AppError):
    """配置错误"""
    code = 'CONFIG_ERROR'
    message = '配置错误'