"""Rebuild the processed dataset and prediction artifact for deployment."""

import process_dataset
import train_model


def main() -> None:
    process_dataset.process_dataset()
    train_model.main()


if __name__ == "__main__":
    main()
