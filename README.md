# Secret Note

Share a note through a link that works only once. Opening the note deletes it.

The note is encrypted in the sender's browser. The key is in the part of the link after `#`, which browsers never send to the server, so the server stores only text it cannot read.

## How it works

```
Browser ── API Gateway ── Lambda ── DynamoDB
```

1. The sender's browser encrypts the note with a new AES-256-GCM key.
2. `POST /notes` stores the encrypted text and returns a random ID.
3. The link is `https://<address>/#<id>.<key>`.
4. The reader presses **Open note**. `POST /notes/{id}/open` reads and deletes the note in one atomic step.
5. The reader's browser decrypts the note.

Loading the link does not open the note, so link previews in chat apps cannot use it up. Unread notes expire after 1 hour, 1 day or 7 days.

## Run it on your computer

You need Python 3.11 or newer. No AWS account is needed: [moto](https://github.com/getmoto/moto) provides an in-memory fake of DynamoDB.

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python local.py
```

Open http://localhost:8000. Notes are lost when the server stops.

## Test

```sh
pytest
```

The Terraform files can also be checked without an AWS account:

```sh
(cd src && zip -qr ../infra/lambda.zip handler.py static)
cd infra
terraform init
terraform validate
terraform test
```

## Deploy

The Terraform files in [infra](infra) describe the whole setup, but it has not been deployed to a real AWS account yet. Running `terraform apply` creates real resources that may cost money, depending on your AWS plan and usage. `terraform destroy` removes them.

## Limitations

- Anyone who has the full link can open the note, so send it over a channel you trust.
- If the connection drops while a note is being opened, the note is lost.
- The reader can still copy the note or take a screenshot.
- You have to trust the server to send the right JavaScript.
- There is no limit per visitor, only a limit of 5 requests per second for the whole API.
