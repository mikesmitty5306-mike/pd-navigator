# Put Trial Navigator on GitHub and your phone

You need to be signed in to the GitHub account that owns the repository. Allow extra time for the first refresh while the runner checks the seeded library.

1. **Push the prepared project.** On this Mac, open Terminal and paste the two lines below. The folder named `public-repo` is the Git checkout. Sign in to GitHub if prompted. If GitHub says the repository does not exist, create an empty public repository named `pd-navigator` under `mikesmitty5306-mike`, then repeat the push. If Git reports conflicting history, stop and keep both copies.

   ```sh
   cd ~/Projects/pd-navigator/public-repo
   git push -u origin main
   ```

2. **Add the two private secrets.** Open the repository on GitHub. Under **Settings → Secrets and variables → Actions**, choose **New repository secret**. Create each of the following separately.

   | Name | What to paste into the Secret box |
   |---|---|
   | `PROFILE_TOML` | Open your private `profile.toml` in a text editor and copy its entire contents, including quotation marks and line breaks. On this Mac it is in the original project folder, one level above the checkout. |
   | `NTFY_TOPIC` | A long, random topic name. A password manager can generate 32 letters and digits. Keep a private copy so you can subscribe on the phone. |

   The hosted alert matcher uses the city, distance, unit and eligibility details in `PROFILE_TOML`. Leave unknown medical details blank or use the example file’s `"unknown"` convention. A recognized city and a numeric travel distance are needed for nearby-study alerts. If you use your own ntfy service, add `NTFY_SERVER` with its HTTPS address and, if required, `NTFY_TOKEN` with a publishing token. The default server is ntfy.sh.

3. **Upload the seed.** On the repository home page, choose **Releases → Draft a new release** (or **Create a new release**). Choose **Select tag**, type `seed-db`, then choose **Create new tag** with **main** as the target. Enter “Trial database” as the release title. Under the attachments box, select **seed/pdnav.sqlite3.gz** inside the prepared checkout. Click **Publish release** and check that **Assets** lists exactly that filename. The initial push may already have started a run and failed while waiting for this asset. Step 5 starts a fresh run.

4. **Enable Pages.** Open **Settings → Pages**. Under **Build and deployment**, set **Source** to **GitHub Actions**. [GitHub’s Pages guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

5. **Run the first refresh.** Open **Actions → Refresh Trial Navigator → Run workflow**. Choose **main**. Tick both **Fetch source updates before publishing** (`refresh_data`) and **Send one ntfy test message** (`send_test_push`). Click the green **Run workflow** button once. Open the run and wait for **build**, **deploy** and **test-push** to turn green. The deployment has a link to your live site. To see the test as a live notification, subscribe in ntfy using step 7 before clicking Run.

6. **Save the site on the phone.** Open [Trial Navigator](https://mikesmitty5306-mike.github.io/pd-navigator/) in the phone browser. On iPhone, use Safari’s **Share → Add to Home Screen**. On Android, use Chrome’s menu and **Add to Home screen**. Open the new shortcut, tap **My details**, enter the details you want to use, then tap **Save details**. Open **Find** for nearby studies or **Trials for me** for the updated ranking. **Clear details** erases the saved form. Browser site-data cleanup also clears it.

7. **Subscribe in ntfy.** Install the ntfy app, allow notifications, tap **+**, and enter the exact private topic from step 2. Select your own server if you configured one. Tap **Subscribe**. The test is titled **Trial Navigator test**. If you subscribed after the run and missed it, run the workflow again with only **Send one ntfy test message** ticked.

GitHub checks the sources hourly at minute 17. Missing secrets disable matching alerts and leave public research updates available. A requested test with missing ntfy settings reports a failure in **test-push**. The phone form and the GitHub alert settings are independent. Edit the repository secret if you want to change which alerts reach the topic. Each subscriber to that topic receives the same generic message.
