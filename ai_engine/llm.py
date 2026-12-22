"""Local instruction-tuned LLM (Hugging Face Transformers). Used for decision / action-item extraction."""
import logging

from ai_engine.jsonutil import as_list, extract_json
from ai_engine.utils import free_memory
from backend.config import settings

log = logging.getLogger("mm")


class LocalLLM:
    def __init__(self, model_name: str = None, device: str = "cpu"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.device = device
        name = model_name or settings.LLM_MODEL
        dtype = torch.float16 if device == "cuda" else torch.float32
        log.info("Loading LLM %s on %s", name, device)
        self.tok = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=dtype, low_cpu_mem_usage=True)
        self.model.to(device).eval()

    def chat(self, system: str, user: str, max_new_tokens: int = 600) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tok(prompt, return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            out = self.model.generate(
                **inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=self.tok.eos_token_id
            )
        return self.tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    def ask_json(self, system: str, user: str, retries: int = 1):
        """Returns a list of items, or None if the model never produced parseable JSON."""
        for _ in range(retries + 1):
            data = as_list(extract_json(self.chat(system, user)))
            if data is not None:
                return data
        return None

    def unload(self) -> None:
        self.model = None
        free_memory()
