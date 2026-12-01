"""Train a LoRA adapter from JSONL conversational prompt/completion records."""
import argparse
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig
from trl import SFTConfig, SFTTrainer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--validation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.train.resolve() == args.validation.resolve():
        parser.error("Use an independent validation file")
    if not torch.cuda.is_available():
        parser.error("This training configuration requires CUDA")

    dataset = load_dataset("json", data_files={"train": str(args.train), "validation": str(args.validation)})
    trainer = SFTTrainer(
        model=args.model,
        train_dataset=dataset["train"],
        eval_dataset=dataset["validation"],
        args=SFTConfig(
            output_dir=str(args.output),
            max_length=1024,
            num_train_epochs=2,
            per_device_train_batch_size=1,
            gradient_accumulation_steps=8,
            learning_rate=2e-4,
            completion_only_loss=True,
            eval_strategy="epoch",
            save_strategy="epoch",
            report_to="none",
            bf16=torch.cuda.is_bf16_supported(),
        ),
        peft_config=LoraConfig(
            task_type="CAUSAL_LM", r=16, lora_alpha=32, lora_dropout=0.05,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        ),
    )
    trainer.train()
    trainer.save_model(str(args.output))
    metrics = trainer.evaluate()
    trainer.log_metrics("eval", metrics)
    trainer.save_metrics("eval", metrics)


if __name__ == "__main__":
    main()
