# Deploying on EC2 under Apache2

Follows the other Flask apps on that server: mod_wsgi, the venv in
`/home/ubuntu/venv`, and HTTPS at the load balancer. The hostname
The site is `tblsite-editor.johnblowe.com`.

## Before you start

1. This folder must be committed and pushed, so the server can pull it.
2. In Route 53, add the hostname, and check that the load balancer's certificate
   covers it.
3. On DigitalOcean, allow the EC2 server's public IP to reach the database (for
   a managed database: "Trusted sources"). Note its host, port and database name.

## On the server, as `ubuntu`

```bash
git clone https://github.com/jblowe/mmap-code.git ~/mmap-code   # or: git -C ~/mmap-code pull
```

```bash
~/venv/bin/pip install -r ~/mmap-code/tblsite-editor/requirements.txt
```

The venv is shared; pip leaves packages that already satisfy the requirements.

Create the server list, with the DigitalOcean details and no passwords:

```bash
mkdir -p ~/mmap-code/tblsite-editor/instance
```

```bash
nano ~/mmap-code/tblsite-editor/instance/servers.json
```

```json
[
  {"name": "Live (DigitalOcean)", "host": "YOUR-DO-HOST", "port": 25060, "dbname": "mmap", "sslmode": "require"}
]
```

## Apache

```bash
sudo cp ~/mmap-code/tblsite-editor/deploy/tblsite-editor.conf /etc/apache2/sites-available/
```

```bash
sudo mkdir -p /var/log/apache2/tblsite-editor
```

```bash
sudo a2enmod rewrite wsgi && sudo a2ensite tblsite-editor
```

```bash
sudo apachectl configtest && sudo systemctl restart apache2
```

A restart interrupts the other sites on the server for a few seconds.

## Check

1. `https://tblsite-editor.johnblowe.com/` shows the sign-in page.
2. Sign in, open a site, press Save without changing anything: it should say
   "Nothing had changed."
3. If the page shows an error, look in `/var/log/apache2/tblsite-editor/`.

## Story export to Box

The button that writes the stories to Box needs the rclone connection `box:` of
the user `ubuntu`, which the photo pipeline already uses. The web app may run one
script as `ubuntu`, which only puts a `.docx` file into the export folder.
Install it once (and again if the script changes):

```bash
sudo install -o root -g root -m 755 ~/mmap-code/tblsite-editor/deploy/tblsite-box-put /usr/local/bin/
```

```bash
sudo visudo -cf ~/mmap-code/tblsite-editor/deploy/tblsite-box-put.sudoers && sudo install -o root -g root -m 440 ~/mmap-code/tblsite-editor/deploy/tblsite-box-put.sudoers /etc/sudoers.d/tblsite-box-put
```

Then restart the app (the `touch` under Updating).

## Database (optional)

The history triggers are optional: see the README. Without them, saving and
deleting on the live database are permanent.

## Updating

```bash
git -C ~/mmap-code pull && touch ~/mmap-code/tblsite-editor/app.wsgi
```

The `touch` reloads the app. Everyone has to sign in again.

## Security notes

- After 10 failed sign-ins for a user, that user is blocked for 15 minutes.
- Anyone on the internet can reach the sign-in page. To limit who can, add a
  WAF rule or Apache basic authentication in front.
