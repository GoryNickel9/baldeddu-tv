"""Download pinned multilingual relevance weights only on the Raspberry."""

from research.goal90.offline_goal90_deberta_fetch import D, fetch, verify

folder = D / "marco"
revision = "1427fd652930e4ba29e8149678df786c240d8825"
url = "https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/" + revision + "/"
files = {
    "config.json": "43ac97f1bef372d4f1d30a32f9a84baffcf6575d",
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
    "onnx/model_qint8_arm64.onnx": "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
}

if __name__ == "__main__":
    fetch(folder, url, files)
