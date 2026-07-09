import re
import logging

logger = logging.getLogger(__name__)

class FileFilterRule:
    """
    代码文件过滤规则引擎
    将所有变动的策略（后缀白名单、正则黑名单）集中收口，方便后续维护。
    """
    # 允许审查的有效文件后缀
    VALID_EXTENSIONS = (".py", ".java", ".go", ".cpp", ".js", ".ts", ".tsx")
    
    # 必须忽略的垃圾文件/自动生成文件（正则匹配）
    IGNORE_PATTERNS = [
        r"package-lock\.json",
        r"yarn\.lock",
        r".*\.min\.js",
        r".*\_test\.py" # 假设我们不审查测试文件本身
    ]

    @classmethod
    def is_valid(cls, filename: str) -> bool:
        """判断一个文件是否需要被 LLM 审查"""
        if not filename.endswith(cls.VALID_EXTENSIONS):
            return False
            
        for pattern in cls.IGNORE_PATTERNS:
            if re.match(pattern, filename):
                return False
                
        return True