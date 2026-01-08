import re

class PrivacyScrubber:
    def __init__(self):
        # 1. Email Regex
        self.email_pattern = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', re.IGNORECASE)
        
        # 2. Mobile Phone (CN)
        # Matches: 13812345678, 138-1234-5678, 138 1234 5678
        # Lookbehind/ahead ensures we don't match parts of longer numbers
        self.mobile_pattern = re.compile(r'(?<!\d)(?:(?:\+?86)|(?:86))?[\s-]?(1[3-9]\d{1}[-\s]?\d{4}[-\s]?\d{4})(?!\d)')
        
        # 3. URL
        # Matches http/https or www.
        self.url_pattern = re.compile(r'(https?://\S+|www\.\S+)', re.IGNORECASE)
        
        # 4. ID Card (CN) - 18 digits or 17 digits + X
        self.id_card_pattern = re.compile(r'(?<!\d)\d{17}[\dXx](?!\d)')

        # 5. WeChat / QQ (Context based)
        # Matches "微信: abcd" or "wx: abcd"
        # We capture the label and the value
        self.wechat_pattern = re.compile(r'(微信|wechat|wx|qq)[\s:：]*([a-zA-Z0-9_-]+)', re.IGNORECASE)

    def scrub(self, text: str) -> str:
        if not text:
            return ""

        scrubbed_text = text

        # Replace Emails
        scrubbed_text = self.email_pattern.sub('[EMAIL_HIDDEN]', scrubbed_text)

        # Replace URLs
        # Note: sometimes URLs contain personal info
        scrubbed_text = self.url_pattern.sub('[URL_HIDDEN]', scrubbed_text)

        # Replace ID Cards
        scrubbed_text = self.id_card_pattern.sub('[ID_CARD_HIDDEN]', scrubbed_text)

        # Replace Mobile Numbers
        # We use a lambda to only replace the number part if it looks like a mobile number
        # But for simplicity and privacy safety, we replace all matches
        scrubbed_text = self.mobile_pattern.sub('[PHONE_HIDDEN]', scrubbed_text)

        # Replace WeChat/QQ
        # For these, we want to keep the label "微信" but hide the value
        def replace_wechat(match):
            label = match.group(1)
            # If the value is purely digits and short (like a year 2020), maybe skip?
            # But QQ is digits. WeChat is alphanumeric.
            # To be safe, we redact it.
            return f'{label}: [HANDLE_HIDDEN]'
        
        scrubbed_text = self.wechat_pattern.sub(replace_wechat, scrubbed_text)

        return scrubbed_text

if __name__ == "__main__":
    # Test cases
    scrubber = PrivacyScrubber()
    
    test_text = """
    张三
    电话：13812345678
    手机: +86 139-8765-4321
    邮箱：zhangsan@example.com
    个人主页：https://zhangsan.dev
    微信：zhangsan_wx
    WeChat: my_wechat_123
    QQ: 123456789
    身份证：11010119900101123X
    项目经历：
    2020-2021年，参与了...
    """
    
    print("Original:")
    print(test_text)
    print("-" * 20)
    print("Scrubbed:")
    print(scrubber.scrub(test_text))
