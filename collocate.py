from collections import Counter

# 1. 파일 읽기
with open("sillok.txt", "r", encoding="utf-8") as f:
    text = f.read()

# 2. 글자 단위로 쪼개기 (한문은 일단 한 글자씩 자릅니다)
#    공백, 줄바꿈, 문장부호는 빼요
tokens = [ch for ch in text if ch.strip() and ch not in "。，、：；「」『』()（）[]"]

# 3. 공기어를 세는 함수
def collocates(tokens, target, window=5):
    counter = Counter()
    for i, tok in enumerate(tokens):
        if tok == target:
            left = tokens[max(0, i-window):i]
            right = tokens[i+1:i+1+window]
            counter.update(left + right)
    return counter

# 4. 내가 알고 싶은 글자를 넣기
target = "民"

result = collocates(tokens, target, window=5)

# 5. 결과 출력 (상위 20개)
print(f"'{target}' 주변에 자주 나오는 글자 TOP 20")
for word, count in result.most_common(20):
    print(word, count)