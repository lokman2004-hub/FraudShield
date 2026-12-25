import { request } from "../api/client";
import { useNavigate } from "react-router-dom";
import { useState, useEffect } from "react";
import {
  ShieldCheck,
  Eye,
  EyeOff,
  ArrowRight,
  Mail,
  LockKeyhole,
  CreditCard,
  TriangleAlert,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "./LoginPage.css";

function Preview() {
  return (
    <aside className="presentation" aria-label="Présentation de FraudShield">
      <div className="brand">
        <ShieldCheck size={34} />
        FraudShield
      </div>
      <div className="pitch">
        <h2>
          Détection et analyse
          <br />
          des fraudes par carte<span>.</span>
        </h2>
        <p>
          Repérez les transactions à examiner et comprenez ce qui a déclenché
          chaque alerte.
        </p>
        <section className="example">
          <div className="line">
            <span>Exemple illustratif</span>
            <strong>
              <TriangleAlert size={14} /> À examiner
            </strong>
          </div>
          <div className="purchase">
            <CreditCard />
            <div>
              Achat en ligne<small>Carte •••• 4829</small>
            </div>
            <b>1 248,90 $</b>
          </div>
          <div className="line">
            <span>
              Score LSTM <b>0,87</b>
            </span>
            <span>
              Seuil <b>0,63</b>
            </span>
          </div>
          <div className="meter" aria-hidden="true" />
        </section>
      </div>
    </aside>
  );
}

export default function LoginPage() {
  const [visible, show] = useState(false);
  const [errors, setErrors] = useState({});
  const [busy, wait] = useState(false);
  const navigate = useNavigate();
  useEffect(() => {
    const title = document.title;
    document.title = "Connexion · FraudShield";
    return () => {
      document.title = title;
    };
  }, []);
  async function submit(e) {
    e.preventDefault();
    const { email, password } = e.currentTarget.elements;
    const issues = {};
    if (!email.value.trim()) issues.email = "Saisissez votre adresse e-mail.";
    else if (!email.validity.valid)
      issues.email = "Adresse invalide. Exemple : nom@entreprise.fr.";
    if (!password.value) issues.password = "Saisissez votre mot de passe.";
    setErrors(issues);

    if (issues.email) email.focus();
    else if (issues.password) password.focus();
    else {
      wait(true);
      try {
        await request("/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            email: email.value.trim(),
            password: password.value,
          }),
        });
        navigate("/tableau-de-bord", { replace: true });
      } catch (err) {
        setErrors({ auth: err.message });
        password.focus();
      } finally {
        wait(false);
      }
      password.value = "";
      show(false);
    }
  }
  function field(name) {
    return {
      id: name,
      name,
      required: true,
      "aria-invalid": !!errors[name],
      "aria-describedby": errors[name] ? name + "-error" : undefined,
      onChange: () => {
        setErrors((old) => ({ ...old, auth: undefined, [name]: undefined }));
      },
    };
  }
  return (
    <div className="login">
      <Preview />
      <main className="access">
        <form noValidate onSubmit={submit}>
          <h1>Connexion</h1>
          <p>Espace analyste FraudShield</p>
          <label htmlFor="email">Adresse e-mail</label>
          <div className="control">
            <Mail />
            <input
              {...field("email")}
              type="email"
              autoComplete="username"
              placeholder="nom@entreprise.fr"
            />
          </div>
          {errors.email && (
            <small role="alert" id="email-error">
              {errors.email}
            </small>
          )}
          <label htmlFor="password">Mot de passe</label>
          <div className="control">
            <LockKeyhole />
            <input
              {...field("password")}
              type={visible ? "text" : "password"}
              autoComplete="current-password"
              placeholder="Votre mot de passe"
            />
            <button
              type="button"
              aria-label={
                (visible ? "Masquer" : "Afficher") + " le mot de passe"
              }
              onClick={() => show(!visible)}
            >
              {visible ? <EyeOff /> : <Eye />}
            </button>
          </div>
          {errors.password && (
            <small role="alert" id="password-error">
              {errors.password}
            </small>
          )}
          <button className="connect" type="submit" disabled={busy}>
            {busy ? "Connexion en cours…" : "Se connecter"} <ArrowRight />
          </button>
          {errors.auth && <small role="alert">{errors.auth}</small>}
        </form>
      </main>
    </div>
  );
}
