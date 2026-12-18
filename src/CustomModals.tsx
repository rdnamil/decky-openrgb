import {
    ConfirmModal,
    TextField,
} from "@decky/ui";
import { useState } from "react";

interface TextInputModalProps {
    closeModal?: () => void;
    onSubmit: (value: string) => void;
    title: string;
}

export const TextInputModal = ({ closeModal, onSubmit, title }: TextInputModalProps) => {
    const [value, setValue] = useState("");

    return (
        <ConfirmModal
            strTitle={title}
            strOKButtonText="Save"
            strCancelButtonText="Cancel"
            bOKDisabled={!value.trim()}
            onOK={() => onSubmit(value.trim())}
            closeModal={closeModal} >
            <TextField
                label="Name"
                value={value}
                onChange={(e) => setValue(e.target.value)} />
        </ConfirmModal>
    );
};
