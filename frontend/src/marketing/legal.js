/* Axcion's Privacy Policy and Terms of Service, rendered by pages/Legal.jsx at /privacy, /terms.
 *
 * WRITTEN FROM THE CODE, NOT FROM A TEMPLATE. Every statement about what Axcion stores, sends or
 * deletes was checked against backend/app when this was written (September 2026, revised
 * December 2026): the providers, the 365-day transcript purge, which integrations can write
 * (Meta Ads and GoHighLevel recruiting; every other connection only reads), the recording notice,
 * and the absence of cookies and analytics. When the product changes one of those, this file has
 * to change with it — a policy that describes last year's data flows is a policy that is wrong.
 *
 * WHAT THE CODE CANNOT SAY is the four constants below. They are the company's to supply, and the
 * finished text deserves a lawyer's read: it makes commitments (deletion on request, notice of
 * changes) as well as descriptions. Until one is filled in, the page reads around it in plain
 * words (see LEGAL_FACTS) rather than inventing a fact: no company name, no governing law.
 *
 * A paragraph is a string, or an array of strings and {fact: "name"} pieces.
 */

import { SITE } from "./content.js";

// TODO(owner): the legal name of the company that operates Axcion, e.g. "Example Holdings, LLC".
// Empty: the documents say "the company that operates Axcion".
export const LEGAL_ENTITY_NAME = "";
// TODO(owner): an address that actually receives mail (hello@axcion.io has no MX record yet —
// see content.js). Empty: falls back to SITE.contactEmail.
export const LEGAL_CONTACT_EMAIL = "";
// TODO(owner): the governing-law state, e.g. "the State of Utah". Empty: the Terms' governing-law
// section is left out rather than guessed.
export const LEGAL_GOVERNING_LAW = "";
// TODO(owner): the date these versions take effect, e.g. "January 1, 2027". Empty: no date shown.
export const LEGAL_EFFECTIVE_DATE = "";

/* `value` is what renders. `fallback` is the plain wording used while a constant is empty, and
   `Cap` the same at the start of a sentence. */
export const LEGAL_FACTS = {
  entity: { value: LEGAL_ENTITY_NAME, fallback: "the company that operates Axcion" },
  entityCap: { value: LEGAL_ENTITY_NAME, fallback: "The company that operates Axcion" },
  contactEmail: { value: LEGAL_CONTACT_EMAIL || SITE.contactEmail, fallback: "us through axcion.io" },
  governingLaw: { value: LEGAL_GOVERNING_LAW, fallback: "" },
  effectiveDate: { value: LEGAL_EFFECTIVE_DATE, fallback: "" },
};

const ENTITY = { fact: "entity" };
const ENTITY_CAP = { fact: "entityCap" };
const CONTACT = { fact: "contactEmail" };
const LAW = { fact: "governingLaw" };

const privacy = {
  title: "Privacy Policy",
  intro: [
    ENTITY_CAP, " (“Axcion”, “we”) makes Axcion, software that real estate teams use to bring their production, books and operations into one place. This policy explains what information we handle, what we use it for, which other companies receive it, and how long we keep it. It covers axcion.io, app.axcion.io and every workspace we host, such as your-team.axcion.io.",
  ],
  sections: [
    {
      id: "roles",
      h: "Whose data it is",
      blocks: [
        "A team that uses Axcion — our customer — decides what goes into its workspace and who can see it. We handle that data on the team’s behalf and to provide the service to it. If you are a member of a workspace, the team that invited you is the first place to take questions about its data.",
        "We also handle a smaller amount of information for ourselves: account and sign-in details, security records, and messages you send us.",
      ],
    },
    {
      id: "information",
      h: "What we handle",
      blocks: [
        { list: [
          "Account details: your name, work email address, role and which parts of the workspace you can open. Passwords are stored only as bcrypt hashes. If you set up an authenticator app, its secret is stored encrypted and its recovery codes are stored as hashes.",
          "Google sign-in, if you use it: your email address, name and whether Google has verified the address. We use them only to match an account your team already created, and we do not keep Google’s tokens.",
          "Data from systems a workspace connects. Depending on which ones it uses — QuickBooks Online, Sisu, Follow Up Boss, GoHighLevel, Stripe, Arive, SkySlope, Zoom and Meta Ads — this can include financial statements and transactions with their payees and memos, real estate transactions, transaction files and the contact details of the clients on them, leads, members and payments, loan records including borrower contact details, who attended a team’s Zoom meetings and webinars, and advertising results.",
          "Messages a workspace sends through Axcion, if it turns recruiting messaging on: the text messages and emails sent to its recruiting contacts through its own GoHighLevel account, the record of each send, and whether the contact consented to texts.",
          "Content a team adds: uploaded documents and images, training material, directory details such as a title, phone number or photo, marketing requests, and questions put to the in-product assistants.",
          "Call recordings and transcripts, only in a workspace that turns call recording on. See “Call recording and transcription” below.",
          "Security records: an audit log of changes to people, access and connections, which can include the email address typed into a failed sign-in. To limit repeated sign-in and lookup attempts we count requests per IP address in memory for a few minutes; we do not store IP addresses in our database.",
        ] },
      ],
    },
    {
      id: "use",
      h: "What we use it for",
      blocks: [
        { list: [
          "To run the service: syncing and reconciling a team’s data, showing it to the people the team gives access, and sending the email the product sends — invitations, password resets, workspace links, deadline reminders and request notifications.",
          "To keep accounts and data secure: authentication, rate limits, two-factor checks and the audit log.",
          "To answer questions asked of the built-in assistants and to read documents uploaded for that purpose, using Anthropic’s models.",
        ] },
        "We do not sell personal information. We do not use a team’s data for advertising, and we do not use it to train AI models.",
        "Most connections to other systems only read: Axcion reads from QuickBooks Online, Sisu, Follow Up Boss, Stripe, Arive, SkySlope and Zoom and does not change anything in them. Two connections can also write, and only when a workspace turns that on and one of its people acts:",
        { list: [
          "Meta Ads. A workspace owner or admin can apply changes to the workspace’s own ad account from Axcion — pausing or activating a campaign, ad set or ad, changing a budget, duplicating, fixing tracking parameters, or creating an ad. Each change is made by a person; previews that change nothing are the default.",
          "GoHighLevel. A workspace that turns on recruiting messaging can, from its own GoHighLevel account, send text messages and emails to its recruiting contacts, add notes and tasks, move a contact between pipeline stages, and book appointments. A text is never sent to a contact who has opted out or who has no recorded consent to texts, and texts are held outside daytime hours in the recipient’s time zone.",
        ] },
      ],
    },
    {
      id: "providers",
      h: "Companies that receive data",
      blocks: [
        "We use these providers to run Axcion. Each receives only what its job needs.",
        { table: {
          head: ["Provider", "What it receives", "Why"],
          rows: [
            ["Railway", "Everything the service stores: the application runs on Railway and its database is hosted there.", "Hosting"],
            ["Cloudflare R2", "Uploaded files: Binder documents, logos and images, training files, request attachments and headshots.", "File storage"],
            ["Anthropic", "The material an AI feature works on — for example an assistant question with the workspace data the asker is allowed to see, a whole uploaded document for Binder to read, or call transcript lines to divide into chapters.", "AI features"],
            ["Recall.ai", "The call itself: its bot joins through the meeting link as a visible participant, then records and transcribes the call. Recall keeps the recording under its own retention policy.", "Call recording, only where a workspace turns it on"],
            ["Resend", "The recipient’s address and the contents of each email the product sends.", "Email delivery"],
            ["Google", "Your sign-in, if you choose Google. Pages also load fonts from Google, which receives your IP address when they do.", "Sign-in and web fonts"],
            ["Stripe", "Billing details for a workspace’s Axcion plan: the billing contact and invoices. Payment details are entered on Stripe’s own pages; Axcion does not see or store card numbers.", "Payments to Axcion"],
          ],
        } },
        "A workspace also connects its own accounts at the systems below. Axcion signs in to each with the workspace’s credentials, so each receives those requests and, where noted, the changes a workspace makes through Axcion.",
        { table: {
          head: ["Provider", "What passes between it and Axcion", "Direction"],
          rows: [
            ["QuickBooks Online (Intuit)", "Financial statements, accounts and transactions.", "Read only"],
            ["Sisu", "Real estate transactions, agents and client contact details.", "Read only"],
            ["Follow Up Boss", "Leads, their sources and activity.", "Read only"],
            ["GoHighLevel", "Contacts, members, pipelines, appointments and payments. With recruiting messaging on: the texts, emails, notes, tasks, stage moves and bookings a workspace sends.", "Read, and write when turned on"],
            ["Stripe (the workspace’s own account)", "Customers, invoices and payments.", "Read only"],
            ["Arive", "Loan records, including borrower contact details.", "Read only"],
            ["SkySlope", "Transaction files and their documents’ status.", "Read only"],
            ["Zoom", "Meeting and webinar attendance: participant names, email addresses and times.", "Read only"],
            ["Meta (Meta Ads)", "Ad accounts, campaigns and results. With ad changes on: the changes a workspace applies.", "Read, and write when turned on"],
          ],
        } },
        "A team can also send data to services it chooses: a marketing request posted to its own Slack workspace or webhook, or a training video embedded from YouTube, Vimeo or Loom. Those services handle it under their own terms.",
        "Our providers may process data in the United States and in other countries where they operate. We may also disclose information when the law requires it.",
      ],
    },
    {
      id: "recording",
      h: "Call recording and transcription",
      blocks: [
        "A workspace can turn on call recording for the calls its clients book with it. When it does, a notetaker bot from Recall.ai joins those calls through the meeting link, records them and produces a transcript. Axcion stores the transcript so the team can review and search its calls, and sends transcript lines to Anthropic to divide a call into chapters.",
        { list: [
          "Notice in the call. The bot appears in the participant list under a name that says it is recording, and as soon as it joins it posts a message in the meeting chat saying that the call is recorded and transcribed and how to object.",
          "Objecting. Anyone on the call can say they do not consent, in the call or in the chat, and the host will remove the bot. Some states require every participant’s consent before a call is recorded; the workspace that books the call is responsible for obtaining it.",
          "Deletion. Transcripts are deleted automatically 365 days after they are stored. To have a recording or transcript deleted sooner, ask the team you met with, or write to us.",
        ] },
      ],
    },
    {
      id: "storage",
      h: "Cookies and browser storage",
      blocks: [
        "Axcion sets no cookies and runs no analytics or advertising trackers. It uses your browser’s own storage to keep you signed in — until the tab closes, or for up to 30 days — to hold a short-lived second-factor check, and to remember a workspace’s branding between visits.",
      ],
    },
    {
      id: "retention",
      h: "How long we keep it",
      blocks: [
        { list: [
          "A workspace’s data is kept while the workspace is active.",
          "Call transcripts are deleted automatically 365 days after they are stored. Recordings stay with Recall.ai under its retention; we do not copy them.",
          "Invitation links expire after 7 days and password reset links after 24 hours.",
          "Records read from GoHighLevel, Arive and Stripe are replaced on every sync, so a record deleted there drops out of Axcion. Records from the other systems stay until they are deleted here.",
          "Deleting a Binder document deletes the stored file with it.",
        ] },
        ["When a team stops using Axcion, its owner can ask us to delete the workspace’s data by writing to ", CONTACT, "."],
      ],
    },
    {
      id: "security",
      h: "Security",
      blocks: [
        "Credentials for connected systems and authenticator secrets are encrypted before they are stored, and a deployed server refuses to start with a default key. Connections to Axcion use HTTPS. Every query is scoped to its own workspace, sensitive areas ask for a second factor again, and sign-in attempts are rate-limited and locked after repeated failures. No system is perfectly secure, and we will tell affected customers without undue delay if their data is compromised.",
      ],
    },
    {
      id: "rights",
      h: "Your choices",
      blocks: [
        ["Depending on where you live, you may have the right to see, correct or delete personal information about you, or to object to how it is used. If the information is in a team’s workspace, send the request to that team: it controls the data, and we will help it respond. For anything else, write to us at ", CONTACT, "."],
        "Axcion is built for businesses and is not directed to children.",
      ],
    },
    {
      id: "changes",
      h: "Changes to this policy",
      blocks: [
        "When this policy changes we will update the date at the top of this page, and we will email workspace owners before a change that affects how their data is used.",
      ],
    },
    {
      id: "contact",
      h: "Contact",
      blocks: [
        [ENTITY_CAP, " — ", CONTACT],
      ],
    },
  ],
};

const terms = {
  title: "Terms of Service",
  intro: [
    "These terms are an agreement between ", ENTITY, " (“Axcion”, “we”) and the organization that uses Axcion (the “customer”), and they also apply to each person the customer invites. If you accept them for an organization, you confirm that you are authorized to. Where the customer has a signed agreement with us, that agreement governs wherever it differs from these terms.",
  ],
  sections: [
    {
      id: "service",
      h: "The service",
      blocks: [
        "Axcion gives each customer its own workspace. People join a workspace by invitation from the customer. We improve the service continually, so features change; features labelled early access are provided as they are and may be changed or withdrawn.",
      ],
    },
    {
      id: "accounts",
      h: "Accounts and access",
      blocks: [
        "The customer decides who is invited and what each person can see, and is responsible for that. Keep your sign-in details to yourself, and tell the customer or us promptly if you think someone else has used your account.",
      ],
    },
    {
      id: "connections",
      h: "Connected systems",
      blocks: [
        "When the customer connects a system such as QuickBooks Online, Sisu or Follow Up Boss, it authorizes Axcion to read data from that system to provide the service. The customer must have the right to connect each system and to share its data with us. Each connected system is governed by its own terms, and we cannot control its availability or the data it returns.",
        "Most connections only read. Two can write when the customer turns that on: Meta Ads, where the customer’s owners and admins can apply changes to its ad account, and GoHighLevel, where the customer can send text messages and emails to its recruiting contacts and update their records. The customer is responsible for what it sends and changes through Axcion, including having each recipient’s consent to be texted and complying with the laws on texting and marketing that apply to it.",
      ],
    },
    {
      id: "data",
      h: "Customer data",
      blocks: [
        "The customer owns its data. It grants us the rights we need to host, process, transmit and display that data to provide and support the service. Our Privacy Policy describes how we handle it.",
      ],
    },
    {
      id: "ai",
      h: "AI features",
      blocks: [
        "Some features use AI to answer questions, read documents or draft work. AI output can be wrong. Check it before relying on it; work the product drafts waits for a person to approve it.",
      ],
    },
    {
      id: "recording",
      h: "Call recording",
      blocks: [
        "If the customer turns on call recording, a recording bot joins calls as a visible participant whose name says it is recording, and posts a notice in the meeting chat when it joins. That notice does not replace the customer’s own obligations: the customer is responsible for giving any notice and obtaining any consent that the law requires before a call is recorded, including the consent of every participant where the law requires it, and for removing the bot when a participant objects.",
      ],
    },
    {
      id: "use",
      h: "Acceptable use",
      blocks: [
        { list: [
          "Do not use Axcion to break the law or to infringe anyone’s rights.",
          "Do not upload or connect data you are not entitled to share.",
          "Do not try to reach another customer’s workspace, probe or overload the service, or get around its security or access controls.",
          "Do not resell or provide the service to others without our written agreement.",
        ] },
      ],
    },
    {
      id: "fees",
      h: "Fees",
      blocks: [
        "Fees, if any, are those set out in the customer’s order or plan.",
      ],
    },
    {
      id: "termination",
      h: "Suspension and ending",
      blocks: [
        "We may suspend access to protect the service, its users or their data, or when these terms are broken, and we will tell the customer when we do unless that would make things worse. The customer may stop using Axcion at any time. When the service ends, access ends; a customer’s data is deleted on request as our Privacy Policy describes.",
      ],
    },
    {
      id: "disclaimers",
      h: "Disclaimers",
      blocks: [
        "Axcion is provided “as is”. Its figures are only as accurate as the systems they come from. It is not financial, tax, legal or compliance advice: compliance deadlines and rules in Binder are aids to your own review, not a substitute for it. To the extent the law allows, we disclaim all warranties not stated in these terms.",
      ],
    },
    {
      id: "liability",
      h: "Limitation of liability",
      blocks: [
        "To the extent the law allows, neither party is liable for indirect, incidental, special or consequential damages, or for lost profits or lost data, and our total liability arising from the service is limited to the fees the customer paid us in the 12 months before the claim.",
      ],
    },
    {
      id: "changes",
      h: "Changes to these terms",
      blocks: [
        "We may update these terms. We will change the date at the top of this page and email workspace owners before a material change takes effect. Continuing to use Axcion after that means accepting the updated terms.",
      ],
    },
    {
      id: "law",
      h: "Governing law",
      requires: "governingLaw",           // left out until LEGAL_GOVERNING_LAW is set
      blocks: [
        ["These terms are governed by the laws of ", LAW, ", and disputes about them will be resolved in the courts located there."],
      ],
    },
    {
      id: "contact",
      h: "Contact",
      blocks: [
        [ENTITY_CAP, " — ", CONTACT],
      ],
    },
  ],
};

export const DOCS = { privacy, terms };
