import { initializeApp } from "firebase/app";
import { getAuth, connectAuthEmulator, inMemoryPersistence, setPersistence, signInWithEmailAndPassword, createUserWithEmailAndPassword, signOut, sendPasswordResetEmail } from "firebase/auth";
import { api } from "./api";
import { firebaseConfig, firebaseConfigured } from "./firebase-config";

const auth = firebaseConfigured ? getAuth(initializeApp(firebaseConfig)) : null;
if (auth && import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL) {
  connectAuthEmulator(auth, import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL, { disableWarnings: true });
}

export async function firebaseSignIn(email: string, password: string, workspace?: { organisation: string; name: string }) {
  if (!auth) throw new Error("Firebase is not configured.");
  await api.get("/api/auth/firebase/ready");
  await setPersistence(auth, inMemoryPersistence);
  try {
    let credential;
    if (workspace) {
      try {
        credential = await createUserWithEmailAndPassword(auth, email, password);
      } catch (err) {
        if ((err as { code?: string }).code !== "auth/email-already-in-use") throw err;
        credential = await signInWithEmailAndPassword(auth, email, password);
      }
    } else {
      credential = await signInWithEmailAndPassword(auth, email, password);
    }
    const id_token = await credential.user.getIdToken();
    await api.post("/api/auth/firebase/session", { id_token, ...workspace });
  } catch (err) {
    if ((err as { code?: string }).code) throw new Error("Sign-in failed. Check your credentials and connection.");
    throw err;
  } finally {
    await signOut(auth);
  }
}

export async function firebaseStepUp(email: string, password: string) {
  if (!auth) throw new Error("Firebase is not configured.");
  await setPersistence(auth, inMemoryPersistence);
  try {
    const credential = await signInWithEmailAndPassword(auth, email, password);
    await api.post("/api/auth/firebase/step-up", { id_token: await credential.user.getIdToken() });
  } catch (err) {
    if ((err as { code?: string }).code) throw new Error("Re-authentication failed.");
    throw err;
  } finally {
    await signOut(auth);
  }
}

export async function resetFirebasePassword(email: string) {
  if (!auth || !email) throw new Error("Enter your email address first.");
  await sendPasswordResetEmail(auth, email);
}
