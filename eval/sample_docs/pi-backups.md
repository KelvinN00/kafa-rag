# Pi Backups

A nightly job at 2 am copies the important configuration folders to a backup location. The job keeps the last seven copies and deletes older ones.

Backed up items include the service definitions, the environment files that hold settings, and the bot configuration. Secret values are stored encrypted and are never copied into a public repository.

To restore, copy the folder back, reload the service definitions and restart the services. After a restore, check each service status before trusting it.

The microSD card is the weakest part of the system, so a periodic image of the whole card is also worth keeping.
