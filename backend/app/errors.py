"""错误只携带固定代码与受控字段名。"""


class ServiceError(Exception):
    def __init__(self, code: str, *fields: str):
        super().__init__(code)
        self.code = code
        self.fields = fields
